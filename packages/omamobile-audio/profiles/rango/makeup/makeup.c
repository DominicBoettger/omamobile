// SPDX-License-Identifier: MIT
// Stereo speaker insert. No controls, allocation, I/O or locks in run().
#include <lv2/core/lv2.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef __FAST_MATH__
#error "Nonfinite input must be detectable"
#endif

#include "lid.h"
#include "fold.h"
enum { N = 1152, DELAY = 2 * N, GROUP = 32, HISTORY = 30 * 48000 / GROUP, CHANGE = 2400 };
typedef double block[N][2];
struct filter {
    double z[3][2];
};
struct window {
    double limit;
    unsigned frames;
};

// One output scale for peak, sliding RMS and displacement. The planner
// uses the original S16 units. Apply the scale exactly once after the
// linked fade, before float conversion. No extra quantization or gain port.
enum { REFERENCE_PEAK = 3072 };
_Static_assert(PROFILE_PEAK > 0 && PROFILE_PEAK < 32767, "profile must fit both S16 polarities");
static const double profile_scale = (double)PROFILE_PEAK / REFERENCE_PEAK;

// S16 units. Reserve four counts for float conversion and PCM rounding.
static const struct window windows[] = {{1376, 960}, {1036, 48000}, {896, 1440000}};
static const double coeff[3][5] = {{.8989201188087463, -1.7978402376174927, .8989201188087463,
                                    -1.7915877103805542, .8040928244590759},
                                   {.9536398649215698, -1.9072797298431396, .9536398649215698,
                                    -1.9006465673446655, .9139129519462585},
                                   {634.25, 1268.5, 634.25, 0, 0}};

#include "grid.h"
enum { POINTS = sizeof(grid) / sizeof(grid[0]) };

struct pair {
    double x, y;
};
struct trace {
    struct pair dry, live, base, slope;
};

struct state {
    struct trace travel[POINTS][2];
    block future, output;
    double input[DELAY][2], tail[N][2];
    struct filter audio[2];
    double bell[2], previous, prior_demand;
    unsigned index, mix, head;
    bool started;
    double energy[HISTORY][2], sum[3][2];
};

struct plugin {
    float *port[5];
    struct state s;
    struct lid lid;
    double maximum, ramp[N];
};

static double filtered(struct filter *f, double x)
{
    for (unsigned j = 0; j < 3; j++) {
        const double *c = coeff[j];
        double *s = f->z[j];
        double y = c[0] * x + s[0];
        s[0] = c[1] * x - c[3] * y + s[1];
        s[1] = c[2] * x - c[4] * y;
        x = fabs(y) < 1e-25 ? 0 : y;
    }
    return x;
}

static double square(double x)
{
    return x * x;
}
// For zero-order-held S16 input the complex state evolves as P*z+B*x.
// Its real part is displacement in model units. |P|<1, so limiting the
// radius at the planned end bounds its free decay. An earlier cut can ring higher.
static double room(double u, double v, double x, double y, double limit, double gain)
{
    if (square(u + gain * x) + square(v + gain * y) <= square(limit))
        return gain;
    double h = fmax(0, square(limit) - square(u) - square(v));
    double d = u * x + v * y, a = square(x) + square(y);
    if (!a || !h)
        return 0;
    double r = sqrt(d * d + h * a);
    return fmin(gain, d > 0 ? h / (r + d) : (r - d) / a);
}

static inline void advance(const struct resonator *r, struct pair *z, double value)
{
    double x = r->re * z->x - r->im * z->y + r->br * value;
    z->y = r->im * z->x + r->re * z->y + r->bi * value;
    z->x = x;
}

// Sliding power over groups. A W-frame interval intersects at most
// W/GROUP+1 complete groups. Include both edges and charge W frames.
// Each future group has energy a+2*b*g+c*g², including the credit
// already committed to the old fade. The coefficients are nonnegative.
struct power {
    double a, b, c;
};
static double energy_cap(struct state *s, unsigned side, double g)
{
    struct power sums[3] = {0}, plan[DELAY / GROUP];
    for (unsigned w = 0; w < 3; w++)
        sums[w].a = s->sum[w][side];
    for (unsigned j = 0; j < DELAY / GROUP; j++) {
        struct power q = {0};
        for (unsigned i = j * GROUP; i < (j + 1) * GROUP; i++) {
            double a = i < N ? s->tail[i][side] : 0;
            double b = s->input[i][side];
            q.a += a * a;
            q.b += a * b;
            q.c += b * b;
        }
        plan[j] = q;
        for (unsigned w = 0; w < 3; w++) {
            unsigned n = windows[w].frames / GROUP;
            struct power *v = &sums[w];
            v->a += q.a;
            v->b += q.b;
            v->c += q.c;
            double max = square(windows[w].limit - 1) * windows[w].frames;
            double h = fmax(0, max - v->a);
            if (g * (2 * v->b + g * v->c) > h)
                g = h ? h / (v->b + sqrt(square(v->b) + v->c * h)) : 0;
            if (j < n) {
                v->a -= s->energy[(s->head + HISTORY + j - n) % HISTORY][side];
            } else {
                v->a -= plan[j - n].a;
                v->b -= plan[j - n].b;
                v->c -= plan[j - n].c;
            }
        }
    }
    return g;
}

static void account(struct state *s)
{
    for (unsigned j = 0; j < N; j += GROUP) {
        for (int c = 0; c < 2; c++) {
            double e = 0;
            for (unsigned i = j; i < j + GROUP; i++)
                e += square(s->output[i][c]);
            for (unsigned w = 0; w < 3; w++) {
                unsigned n = windows[w].frames / GROUP;
                s->sum[w][c] += e - s->energy[(s->head + HISTORY - n) % HISTORY][c];
            }
            s->energy[s->head][c] = e;
        }
        s->head = (s->head + 1) % HISTORY;
    }
}

// One linked gain per 24 ms. The previous plan already contains a
// complete cos² fade to silence. Add a sin² rise on the same samples
// and a cos² fade on the next hop. The zero addition stays feasible.
// Constrain the running real displacement including the retained tail,
// then the terminal radius for the rest of the free response.
static void process(struct plugin *p)
{
    struct state *s = &p->s;
    double demand = 0;
    for (unsigned j = 0; j < POINTS; j++) {
        const struct resonator *r = &grid[j];
        for (unsigned c = 0; c < 2; c++) {
            struct pair *z = &s->travel[j][c].dry;
            double peak = 0;
            for (unsigned i = 0; i < N; i++) {
                advance(r, z, s->future[i][c]);
                peak = fmax(peak, fabs(z->x));
            }
            demand = fmax(demand, peak / (r->peak[c] - 4));
        }
    }
    for (unsigned i = 0; i < N; i++) {
        for (unsigned c = 0; c < 2; c++) {
            double x = s->future[i][c];
            demand = fmax(demand, fabs(x) / (REFERENCE_PEAK - 1));
            s->input[i][c] *= s->started ? p->ramp[i] : 1;
            s->input[i + N][c] = x * (1 - p->ramp[i]);
        }
    }
    double g = fmin(p->maximum, .95 / fmax(1e-12, fmax(demand, s->prior_demand)));
    s->prior_demand = demand;
    // 0.48 dB per hop, 6 dB in 300 ms. Allow recovery from zero.
    if (s->started)
        g = fmin(g, fmax(.001, s->previous * 1.0568175092136585));
    for (unsigned c = 0; c < 2; c++) {
        for (unsigned i = 0; i < DELAY; i++) {
            double d = fabs(s->input[i][c]);
            double old = i < N ? fabs(s->tail[i][c]) : 0;
            if (old + g * d > REFERENCE_PEAK - 1 && d > 0)
                g = fmax(0, (REFERENCE_PEAK - 1 - old) / d);
        }
        g = energy_cap(s, c, g);
    }
    for (unsigned j = 0; j < POINTS; j++) {
        const struct resonator *r = &grid[j];
        for (unsigned c = 0; c < 2; c++) {
            struct trace *t = &s->travel[j][c];
            struct pair a = t->live, b = {0};
            double limit = r->peak[c] - 4;
            for (unsigned i = 0; i < DELAY; i++) {
                advance(r, &a, i < N ? s->tail[i][c] : 0);
                advance(r, &b, s->input[i][c]);
                if (fabs(a.x + g * b.x) > limit && b.x != 0)
                    g = fmax(0, (copysign(limit, b.x) - a.x) / b.x);
                if (i == N - 1) {
                    t->base = a;
                    t->slope = b;
                }
            }
            g = room(a.x, a.y, b.x, b.y, limit, g);
        }
    }
    for (unsigned j = 0; j < POINTS; j++)
        for (unsigned c = 0; c < 2; c++) {
            struct trace *t = &s->travel[j][c];
            t->live.x = t->base.x + g * t->slope.x;
            t->live.y = t->base.y + g * t->slope.y;
        }
    for (unsigned i = 0; i < N; i++)
        for (unsigned c = 0; c < 2; c++) {
            s->output[i][c] = s->tail[i][c] + g * s->input[i][c];
            s->tail[i][c] = g * s->input[i + N][c];
            s->input[i][c] = s->future[i][c];
        }
    s->previous = g;
    s->started = true;
    account(s);
}

static void activate(LV2_Handle handle)
{
    struct plugin *p = handle;
    memset(&p->s, 0, sizeof(p->s));
    p->s.mix = atomic_load(&p->lid.closed) ? CHANGE : 0;
    if (p->port[4])
        *p->port[4] = DELAY;
}

static LV2_Handle create(const LV2_Descriptor *desc, double rate, const char *path,
                         const LV2_Feature *const *features)
{
    (void)desc;
    (void)path;
    (void)features;
    if (rate != 48000)
        return NULL;
    struct plugin *p = calloc(1, sizeof(*p));
    if (p) {
        p->maximum = 1.9952623149688795;
        if (!lid_init(&p->lid)) {
            free(p);
            return NULL;
        }
        for (unsigned i = 0; i < N; i++)
            p->ramp[i] = square(sin((i + 1) * 1.5707963267948966 / N));
        activate(p);
    }
    return p;
}

static void connect_port(LV2_Handle handle, uint32_t port, void *data)
{
    struct plugin *p = handle;
    if (port < 5)
        p->port[port] = data;
}

static void run(LV2_Handle handle, uint32_t frames)
{
    struct plugin *p = handle;
    struct state *s = &p->s;
    bool closed = atomic_load(&p->lid.closed);
    if (p->port[4])
        *p->port[4] = DELAY;
    for (uint32_t i = 0; i < frames; i++) {
        for (unsigned c = 0; c < 2; c++) {
            float x = p->port[c][i];
            double v = isfinite(x) ? fmin(1, fmax(-1, x)) : 0;
            if (c == 0) {
                // Keep both paths warm. Only the mix changes with the lid.
                const double *b = fold_eq;
                double y = b[0] * v + s->bell[0];
                s->bell[0] = b[1] * v - b[3] * y + s->bell[1];
                s->bell[1] = b[2] * v - b[4] * y;
                if (closed && s->mix < CHANGE)
                    s->mix++;
                if (!closed && s->mix > 0)
                    s->mix--;
                v += (y - v) * ((double)s->mix / CHANGE);
            }
            s->future[s->index][c] = filtered(&s->audio[c], v);
        }
        for (unsigned c = 0; c < 2; c++)
            p->port[c + 2][i] =
                fmax(-PROFILE_PEAK, fmin(PROFILE_PEAK, s->output[s->index][c] * profile_scale)) /
                32768;
        if (++s->index == N) {
            s->index = 0;
            process(p);
        }
    }
}
static void destroy(LV2_Handle handle)
{
    struct plugin *p = handle;
    lid_clear(&p->lid);
    free(p);
}

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index)
{
    static const LV2_Descriptor desc = {
        .URI = "urn:omamobile:rango:makeup",
        .instantiate = create,
        .connect_port = connect_port,
        .activate = activate,
        .run = run,
        .deactivate = activate,
        .cleanup = destroy,
    };
    return index == 0 ? &desc : NULL;
}
