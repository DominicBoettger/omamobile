// SPDX-License-Identifier: MIT
// Stereo speaker insert. No controls, allocation, I/O or locks in run().
#include <lv2/core/lv2.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef __FAST_MATH__
#error "Nonfinite input must be detectable"
#endif

enum { N = 32, HORIZON = 4 };  // Six blocks of look-ahead total 4 ms at 48 kHz
typedef double block[N][2];
struct filter { double z[3][2]; };
struct window { double limit, rate, ms; };

// One output scale for peak, sliding RMS and displacement. The planner
// uses the original S16 units. Apply the scale exactly once after the
// linked fade, before float conversion. No extra quantization or gain port.
enum { REFERENCE_PEAK = 3072 };
_Static_assert(PROFILE_PEAK > 0 && PROFILE_PEAK < 32767, "profile must fit both S16 polarities");
static const double profile_scale = (double)PROFILE_PEAK / REFERENCE_PEAK;

// S16 units. Reserve four counts for float conversion and PCM rounding.
static const struct window windows[] = {
    {1376, 1240, 20}, {1036, 995, 1000}, {896, 880, 30000}
};
static const double coeff[3][5] = {
    {.8989201188087463,-1.7978402376174927,.8989201188087463,-1.7915877103805542,.8040928244590759},
    {.9536398649215698,-1.9072797298431396,.9536398649215698,-1.9006465673446655,.9139129519462585},
    {634.25, 1268.5, 634.25, 0, 0}
};

#include "grid.h"
enum { POINTS = sizeof(grid)/sizeof(grid[0]) };

struct state {
    double z[POINTS][2][2], queue[N*HORIZON][2], fade[N*HORIZON][2];
    block input, preview, pending, output;
    struct filter detector[2], audio[2];
    unsigned index;
    double boost, preview_cap, ceiling, credit[3], previous;
};

struct plugin {
    float *port[4];
    struct state s;
    double maximum;
};

static double filtered(struct filter *f, double x)
{
    for (unsigned j = 0; j < 3; j++) {
        const double *c = coeff[j];
        double *s = f->z[j];
        double y = c[0]*x + s[0];
        s[0] = c[1]*x - c[3]*y + s[1];
        s[1] = c[2]*x - c[4]*y;
        x = fabs(y) < 1e-25 ? 0 : y;
    }
    return x;
}

static double square(double x) { return x*x; }
static double blend(double a, double b, unsigned i)
{
    return a + (b-a)*((i+1.0)/N);
}

// For zero-order-held S16 input the complex state evolves as P*z+B*x.
// Its real part is displacement in model units. |P|<1, so limiting the
// radius bounds any subsequent unforced decay, including an abrupt stop.
static double room(double u, double v, double x, double y, double limit, double gain)
{
    if (square(u+gain*x)+square(v+gain*y) <= square(limit))
        return gain;
    double h = fmax(0, square(limit)-square(u)-square(v));
    double d = u*x+v*y, a = square(x)+square(y);
    if (!a || !h)
        return 0;
    double r = sqrt(d*d + h*a);
    return fmin(gain, d > 0 ? h/(r+d) : (r-d)/a);
}

// Plan a complete fade to zero. Retain the unplayed part of the last
// feasible plan. Appending zeros preserves feasibility. The response is
// affine in the blend between that plan and this block's proposed output.
// Intersect the permitted intervals for a *single* blend on both channels.
// At the end of the fade also bound the radius for infinite free decay.
static void travel(struct state *s)
{
    const int frames = N*HORIZON;
    double delta[N*HORIZON][2], gain = 1;
    memcpy(s->queue + frames-N, s->output, sizeof(block));
    for (int i = 0; i < frames; i++) {
        double f = fmax(0,(i+1.0-N)/(frames-N));
        double envelope = 1-f*f*(3-2*f);
        for (int c = 0; c < 2; c++)
            delta[i][c] = envelope*s->queue[i][c]-s->fade[i][c];
    }
    for (unsigned j = 0; j < POINTS; j++) {
        const struct resonator *r = &grid[j];
        for (unsigned c = 0; c < 2; c++) {
            double u = s->z[j][c][0], v = s->z[j][c][1];
            double x = 0, y = 0, limit = r->peak[c]-4;
            for (int i = 0; i < frames; i++) {
                double old = s->fade[i][c], d = delta[i][c];
                double a = r->re*u-r->im*v+r->br*old;
                double b = r->im*u+r->re*v+r->bi*old;
                double e = r->re*x-r->im*y+r->br*d;
                double f = r->im*x+r->re*y+r->bi*d;
                u = a; v = b; x = e; y = f;
                if (fabs(u+gain*x) > limit && x != 0)
                    gain = fmax(0,(copysign(limit,x)-u)/x);
            }
            gain = room(u,v,x,y,limit,gain);
        }
    }
    for (int i = 0; i < frames; i++)
        for (unsigned c = 0; c < 2; c++)
            s->fade[i][c] += gain*delta[i][c];
    memcpy(s->output, s->fade, sizeof(block));
    memmove(s->queue, s->queue+N, sizeof(block)*(HORIZON-1));
    memmove(s->fade, s->fade+N, sizeof(block)*(HORIZON-1));
    memset(s->fade+frames-N, 0, sizeof(block));
    for (unsigned j = 0; j < POINTS; j++) {
        const struct resonator *r = &grid[j];
        for (unsigned c = 0; c < 2; c++) {
            double *z = s->z[j][c];
            for (int i = 0; i < N; i++) {
                double x = s->output[i][c];
                double u = r->re*z[0]-r->im*z[1]+r->br*x;
                z[1] = r->im*z[0]+r->re*z[1]+r->bi*x;
                z[0] = u;
            }
        }
    }
}

// Sidechain uses the unboosted electrical response, including the FIR.
// Back off across the whole incoming block, release over about 120 ms.
static void process(struct state *s, double maximum)
{
    double peak = 0, raw = 0, energy[2] = {0};
    for (unsigned i = 0; i < N; i++)
        for (unsigned c = 0; c < 2; c++) {
            raw = fmax(raw, fabs(s->input[i][c]));
            double x = filtered(&s->detector[c], s->input[i][c]);
            peak = fmax(peak, fabs(x));
            energy[c] += square(x);
        }
    double rms = sqrt(fmax(energy[0], energy[1])/N);
    double target = fmax(1, fmin(maximum, fmin(2650/fmax(peak,1), 1020/fmax(rms,1))));
    // Bound both ramp endpoints by the peak of the block they cover.
    target = fmin(target, 1/fmax(raw, .5));
    double boost = fmin(s->preview_cap, fmin(target, s->boost + (maximum-s->boost)/180));
    block next;
    double next_peak = 0, next_energy[2] = {0}, power[2] = {0};
    for (unsigned i = 0; i < N; i++)
        for (unsigned c = 0; c < 2; c++) {
            double x = s->preview[i][c]*blend(s->boost, boost, i);
            x = filtered(&s->audio[c], x);
            next[i][c] = x;
            next_peak = fmax(next_peak, fabs(x));
            next_energy[c] += square(x);
            power[c] += square(s->pending[i][c]);
        }
    s->boost = boost;
    s->preview_cap = target;
    memcpy(s->preview, s->input, sizeof(s->preview));

    // Budget the larger channel power. A W-block interval can intersect
    // W+1 blocks. Over those blocks spend at most (W+1)*rate^2 plus
    // initial credit. Start empty so resetting never grants new energy.
    double bound = REFERENCE_PEAK, allow = square(bound);
    double p = fmax(power[0], power[1])/N;
    double q = fmax(next_energy[0], next_energy[1])/N;
    for (unsigned j = 0; j < 3; j++) {
        double rate = square(windows[j].rate);
        double spend = fmin(p, rate + s->credit[j]);
        allow = fmin(allow, rate + (s->credit[j] + rate - spend)/8);
    }
    // Predict one block ahead using the worst possible current spend.
    // The endpoints and every interpolated sample obey the pending cap.
    double cap = fmin(1, fmin(bound/fmax(next_peak,1), sqrt(allow/fmax(q,1))));
    double end = fmin(s->ceiling, fmin(cap, s->previous + .01));

    for (unsigned i = 0; i < N; i++)
        for (unsigned c = 0; c < 2; c++)
            s->output[i][c] = s->pending[i][c]*blend(s->previous, end, i);
    travel(s);
    double spent = p*square(fmax(s->previous, end));
    for (unsigned j = 0; j < 3; j++) {
        const struct window *w = &windows[j];
        double rate = square(w->rate);
        double capacity = (w->ms*48/N)*(square(w->limit)-rate)-rate;
        s->credit[j] = fmax(0, fmin(capacity, s->credit[j]+rate-spent));
    }
    s->previous = end;
    s->ceiling = cap;
    memcpy(s->pending, next, sizeof(next));
}

static void activate(LV2_Handle handle)
{
    struct plugin *p = handle;
    memset(&p->s, 0, sizeof(p->s));
    p->s.preview_cap = p->s.boost = p->maximum;
    p->s.ceiling = p->s.previous = 1;
}

static LV2_Handle create(const LV2_Descriptor *desc, double rate,
                         const char *path, const LV2_Feature *const *features)
{
    (void)desc;
    (void)path;
    (void)features;
    if (rate != 48000)
        return NULL;
    struct plugin *p = calloc(1, sizeof(*p));
    if (p) {
        p->maximum = 1.9952623149688795;
        activate(p);
    }
    return p;
}

static void connect_port(LV2_Handle handle, uint32_t port, void *data)
{
    struct plugin *p = handle;
    if (port < 4)
        p->port[port] = data;
}

static void run(LV2_Handle handle, uint32_t frames)
{
    struct plugin *p = handle;
    struct state *s = &p->s;
    for (uint32_t i = 0; i < frames; i++) {
        for (unsigned c = 0; c < 2; c++) {
            float x = p->port[c][i];
            s->input[s->index][c] = isfinite(x) ? fmin(1, fmax(-1,x)) : 0;
        }
        for (unsigned c = 0; c < 2; c++)
            p->port[c+2][i] = fmax(-PROFILE_PEAK, fmin(PROFILE_PEAK,
                s->output[s->index][c] * profile_scale)) / 32768;
        if (++s->index == N) {
            s->index = 0;
            process(s, p->maximum);
        }
    }
}
LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index)
{
    static const LV2_Descriptor desc = {
        .URI = "urn:omamobile:rango:makeup", .instantiate = create,
        .connect_port = connect_port, .activate = activate,
        .run = run, .deactivate = activate, .cleanup = free,
    };
    return index == 0 ? &desc : NULL;
}
