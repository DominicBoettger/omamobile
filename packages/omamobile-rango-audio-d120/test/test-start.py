#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Who may start the pair, and when: the real request, clock point, queue
and stop functions of cs35l43.c with stubbed locks, timers and workers.

Every lock is checked to be free where a function waits for a worker.
Usage: test-start.py <linux tree>
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

codec = (Path(sys.argv[1]) / "sound/soc/codecs/cs35l43.c").read_text()


def fn(name):
    """The definition of @name, not a declaration or a call."""
    for m in re.finditer(rf"^(?:static |int |void )[^;{{}}=]*?\b{name}\([^;{{}}]*\)\n\{{", codec, re.M):
        return codec[m.start():codec.index("\n}\n", m.start()) + 3] + "\n"
    raise SystemExit(f"{name}: not found")


EP1 = ["cs35l43_ep1_at_end", "cs35l43_ep1_stopping", "cs35l43_stop_requested", "cs35l43_stop_before_arm", "cs35l43_ep1_validate", "cs35l43_play_permitted", "cs35l43_ep1_begin", "cs35l43_ep1_error", "cs35l43_ep1_run", "cs35l43_ep1_advance", "cs35l43_ep1_read",
       "cs35l43_ep1_write", "cs35l43_ep1_fault", "cs35l43_ep1_unbind", "cs35l43_ep1_check", "cs35l43_ep1_ready", "cs35l43_ep1_steady"]
state = codec[:codec.index("} rango_ep1;\n") + 13]
state = state[state.rindex("static struct {\n"):]
limits = "".join(re.findall(r"^#define CS35L43_(?:EP1_|CLOCK_)\w+\t.*\n", codec, re.M))
STOP = codec[codec.index("struct cs35l43_stop {\n"):]
STOP = STOP[:STOP.index("};\n") + 3]
NAMES = ["cs35l43_trial_valid", "cs35l43_daily_halt", "cs35l43_daily_drain", "cs35l43_start_queue", "cs35l43_clock_look", "cs35l43_start_refused",
         "cs35l43_play_cold", "cs35l43_cold_pair", "cs35l43_warm_play", "cs35l43_daily_start", "cs35l43_receiver_start", "cs35l43_receiver_sync", "cs35l43_amp_sync",
         "cs35l43_start_work", "cs35l43_stop_run", "cs35l43_stop_enter", "cs35l43_request",
         "cs35l43_request_stop_work", "cs35l43_main_amp_event", "cs35l43_member", "cs35l43_clock_fire",
         "cs35l43_clock_work", "cs35l43_clock_stop_work", "cs35l43_set_tdm_clock"]

HARNESS = r'''
#include <assert.h>
#define max(a,b) ((a)>(b)?(a):(b))
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t u64; typedef u64 ktime_t;
#define NSEC_PER_MSEC 1000000ULL
#define div_u64(a, b) ((a) / (b))
#define NSEC_PER_SEC 1000000000ULL
#define CS35L43_STOP_NS (30 * NSEC_PER_MSEC)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define U64_MAX UINT64_MAX
#define container_of(p, t, m) ((t *)((char *)(p) - __builtin_offsetof(t, m)))
#define SND_SOC_DAPM_POST_PMU 2
#define SND_SOC_DAPM_POST_PMD 8
#define EXPORT_SYMBOL_GPL(x)
#define HRTIMER_MODE_ABS 0
#define dev_err(d, ...) (errors++)
#define dev_info(d, ...) ((void)0)
struct mutex { int held; unsigned int acquisitions; };
static struct mutex rango_lock;
static struct mutex *lock_(struct mutex *m) { assert(!m->held); m->held = 1; m->acquisitions++; return m; }
static void unlock_(struct mutex **m) { assert((*m)->held); (*m)->held = 0; }
#define CAT_(a, b) a##b
#define CAT(a, b) CAT_(a, b)
#define GUARD_mutex __attribute__((cleanup(unlock_), unused)) struct mutex *CAT(g, __COUNTER__) = lock_
#define guard(t) GUARD_##t
#define scoped_guard(t, m) \
	for (struct mutex *g_ __attribute__((cleanup(unlock_))) = lock_(m), *once_ = g_; once_; once_ = NULL)
#define GUARD_raw_spinlock_irqsave GUARD_mutex
typedef struct mutex raw_spinlock_t;
#define raw_spin_lock_irqsave(l, f) ((void)((f) = 0), (void)lock_(l))
#define raw_spin_unlock_irqrestore(l, f) do { struct mutex *u_ = (l); (void)(f); unlock_(&u_); } while (0)
#define lockdep_assert_held(m) assert((m)->held)
typedef struct { u64 v; } atomic64_t; typedef struct { int v; } atomic_t;
#define atomic64_read(a) ((a)->v)
#define atomic64_inc(a) (assert(rango_lock.held), (a)->v++)
#define atomic_set(a, x) ((a)->v = (x))
enum hrtimer_restart { HRTIMER_NORESTART, HRTIMER_RESTART };
struct hrtimer { bool on; u64 at; };
struct work_struct { bool pending; }; struct kthread_work; typedef void (*kthread_work_func_t)(struct kthread_work *);
struct kthread_work { bool pending; kthread_work_func_t func; struct kthread_work *next; }; struct kthread_worker { int x; };
static int errors, queued, starts, rx_starts, offs, cancels, fires, trips;
static bool sleeping;
static int system_highpri_wq;
#define hrtimer_active(t) ((t)->on)
#define work_pending(w) ((w)->pending)
#define ns_to_ktime(x) (x)
static u64 now;
static u64 ktime_get_boottime_ns(void) { return now; }
static void hrtimer_start(struct hrtimer *t, ktime_t k, int m) { t->on = true; t->at = k; }
static void free_(void) { assert(!rango_lock.held); }
static void hrtimer_cancel(struct hrtimer *t) { free_(); t->on = false; }
static bool queue_work(int wq, struct work_struct *w) { bool n = !w->pending; w->pending = true; return n; }
static void (*in_cancel)(void);
static int no_preempt;
#define preempt_disable() (no_preempt++)
#define preempt_enable() (no_preempt--)
#define mutex_lock(m) ((void)lock_(m))
static void mutex_unlock(struct mutex *m) { unlock_(&m); }
static void cancel_work_sync(struct work_struct *w);
static bool in_work, in_stop;
static int stops, lates;
static struct kthread_work *head;	/* the one thread: first in, first out */
static bool gate_held(void);
static struct kthread_work *start_work(void);
static void kthread_init_work(struct kthread_work *w, kthread_work_func_t f) { *w = (struct kthread_work){ .func = f }; }
static bool kthread_queue_work(struct kthread_worker *k, struct kthread_work *w)
{
	struct kthread_work **p = &head;
	assert(k);
	if (w->pending) return false;
	/* A start is queued under rango_lock; a stop with none of the locks. */
	if (w == start_work()) { assert(rango_lock.held); queued++; }
	else { assert(!rango_lock.held && !gate_held() && !in_work && no_preempt == 1); stops++; }
	while (*p) p = &(*p)->next;
	w->pending = true; w->next = NULL; *p = w;
	return true;
}
static bool step(void)
{
	struct kthread_work *w = head;
	if (!w) return false;
	head = w->next; w->pending = false;
	in_work = true; in_stop = w != start_work(); w->func(w); in_work = in_stop = false;
	assert(!rango_lock.held && !gate_held());
	return true;
}
/* Waiting: never from the thread, never with a lock it takes. */
static void kthread_flush_work(struct kthread_work *w)
{
	assert(!in_work && !rango_lock.held && !gate_held() && !no_preempt);
	if (in_cancel) { void (*f)(void) = in_cancel; in_cancel = NULL; f(); }
	while (w->pending) assert(step());
}
struct device { int x; };
struct cs35l43_protection { struct { int result; struct { int state; } mailbox; } trace; bool playing, initialized, error, off_error, tdm_running, play_attempted, pause_attempted; u64 epoch; int spi; };
struct snd_soc_component { struct cs35l43_private *p; };
struct cs35l43_private {
	struct device *dev; struct cs35l43_protection *protection; struct snd_soc_component *component;
	bool amp_powered, amp_requested, clock_ready, clock_pending, clock_stopping, clock_again; u64 clock_edge, clock_last, clock_steady, clock_epoch;
	struct hrtimer clock_timer; struct work_struct clock_work; int side;
};
struct dapm { struct snd_soc_component *c; }; struct snd_soc_dapm_widget { struct dapm *dapm; }; struct snd_kcontrol { int x; };
#define snd_soc_dapm_to_component(d) ((d)->c)
#define snd_soc_component_get_drvdata(c) ((c)->p)
static struct cs35l43_private *rango_amps[2];
static atomic64_t rango_generation = { 7 };
struct cs35l43_mark { u64 at; };
static u64 mark_at;
static struct cs35l43_mark cs35l43_mark_now(void) { return (struct cs35l43_mark){ ++mark_at }; }
static struct {
	struct hrtimer timer; struct work_struct work; struct kthread_worker *starter; struct kthread_work start;
	struct mutex gate, setup; bool was_warm, cancelled, ended, halted; unsigned int played; struct cs35l43_mark halt_call, halt; bool active, receiver, rx, r_refused;
	atomic_t live, missed; u64 ticks; bool active_; int puts; bool starting, prearm; u64 gen, start_gen; struct cs35l43_mark halt_queued, halt_entry;
} rango_daily;
static bool gate_held(void) { return rango_daily.gate.held; }
static struct kthread_work *start_work(void) { return &rango_daily.start; }
/* The guard is waited for on the thread, after the halt, before a generation. */
static u64 drained_gen;
static void cancel_work_sync(struct work_struct *w)
{
	free_(); w->pending = false;
	assert(in_stop && rango_daily.halted);
	if (w == &rango_daily.work) drained_gen = rango_generation.v;
}
static bool prot_sleeping(void) { return sleeping; }
static int prot_preloaded(void *p) { return 0; }
static int prot_power(void *a) { return 0; }
static int prot_route(void *a) { return 0; }
static bool cs35l43_left(struct cs35l43_private *a) { return !a->side; }
static int spi_get_chipselect(int spi, int i) { return spi; }
static int stopping;
static void cs35l43_cutoff_stopping(u64 s) { assert(rango_daily.gate.held && no_preempt == 1 && !in_work); stopping++; }
static void cs35l43_cutoff_fire(const char *w) { fires++; }
static bool cs35l43_cutoff_latched(void) { return false; }
static int faults;
static int cs35l43_pair_off(void *a, int f) { assert(rango_lock.held); offs++; faults += !!f; return f; }
static int stream_rc; static bool armed_;
static int cs35l43_stream_valid(u64 end) { return stream_rc; }
static bool cs35l43_cutoff_armed(void) { return armed_; }
static int stop_rc;
static int cs35l43_pair_stop(struct cs35l43_private *a, int f)
{ assert(rango_lock.held && (in_work || !rango_daily.active)); offs++; rango_daily.active = false; return f ?: stop_rc; }
static void cs35l43_daily_fault(int e) { trips++; }
static void cs35l43_receiver_check_(void) {}
static int start_rc;
/* What the checks before PLAY take, and what happens during them. */
struct cs35l43_trial { u64 end; bool before_play,running[2]; };
#define CS35L43_AUDIO_STATE_RUNNING 2
#define cs35l43_daily_armed(t) cs35l43_trial_valid((t)->end)
static struct { struct cs35l43_trial start; } rango_trials;
static struct cs35l43_trial *cs35l43_trial_init(struct cs35l43_trial *t) { return t; }
static void (*in_check)(void); static u64 check_ns;
static u64 write_ns; static int stage;
static int plays[2], level_rc, inject; static unsigned int left_gate;
static void feed(void);
static int cs35l43_levels_(void)
{
	now += check_ns; if (check_ns) feed();
	if (in_check) { void (*f)(void) = in_check; in_check = NULL; f(); }
	return level_rc;
}
static int cs35l43_daily_levels(void *a, bool e) { return cs35l43_levels_(); }
static int cs35l43_receiver_levels(void *a, bool e) { return cs35l43_levels_(); }
static int cs35l43_tdm_check(void *a, int i) { return 0; }
static u64 bound_(void);
static int prot_command(struct cs35l43_private *a, bool play)
{
	assert(play && bound_() && gate_held()); plays[a->side]++;
	if (!a->side) {
		left_gate = rango_daily.gate.acquisitions;
		if (inject == 1) return -ECANCELED;
		if (inject == 2) return -EIO;
		if (inject == 3) stream_rc = -ECANCELED;
		if (inject == 4) now += 20 * NSEC_PER_MSEC;
        now += write_ns;
	} else {
		assert(plays[0] == plays[1]);
		assert(rango_daily.gate.acquisitions == left_gate + rango_daily.was_warm);
		if (inject == 5) return -EIO;
	}
	return 0;
}

static int prot_prepare_play(struct cs35l43_private *a)
{
    assert(!gate_held() && plays[0]==plays[1]);
    stage = a->side + 1;
    return inject == 6+a->side ? -EIO : 0;
}
static int prot_send_play(struct cs35l43_private *a)
{
    assert(stage == 2+a->side);
    stage++;
    return prot_command(a, true);
}
static void usleep_range(int min, int max)
{
    assert(!gate_held() && stage++ == 4 && min==2000 && max==2200);
    now += 2000000;
    if (inject == 12) rango_daily.halted=true;
}
static int prot_play_reply(struct cs35l43_private *a)
{
    assert(!gate_held() && stage++ == 5+a->side);
    return inject == 8+a->side ? -EIO : 0;
}
static int prot_apply_play(struct cs35l43_private *a)
{
    assert(!gate_held() && stage++ == 7+a->side);
    return inject == 10+a->side ? -EIO : 0;
}
#define BIT(n) (1U << (n))
#define cs35l43_pair_history() 0

static int start_(int *n)
{ assert(in_work && rango_lock.held && bound_() && rango_daily.active && rango_daily.starting && !rango_daily.halted); (*n)++; return start_rc; }
static int cs35l43_warm_play(struct cs35l43_trial *t);
static int cs35l43_daily_power(struct cs35l43_trial *t, u64 g) {
    if (rango_daily.was_warm) {
        assert(!plays[0] && !plays[1]);
        armed_ = true;
        t->end = now + 30000000;
        t->before_play = true;
        int ret = cs35l43_warm_play(t);
        if (ret) return ret;
        assert(!t->before_play);
    }
    assert(plays[0] && plays[1]); return start_(&starts);
}
static int cs35l43_receiver_power(struct cs35l43_trial *t, u64 g) { assert(!plays[0] && !plays[1]); return start_(&rx_starts); }
static void cs35l43_report_save(struct cs35l43_trial *t, u64 s, int rc) {}
static bool cs35l43_stop_requested(void);
static int cs35l43_start_failed(struct cs35l43_private *a, struct cs35l43_trial *t, int ret)
{ rango_daily.starting = rango_daily.active = false; return cs35l43_pair_off(a, ret == -ECANCELED && rango_daily.cancelled && cs35l43_stop_requested() ? 0 : ret); }
static void cs35l43_cutoff_trip(const char *w) { trips++; }
static void feed(void);
'''

MAIN = r'''
static struct device dev; static struct cs35l43_protection prot[2]; static struct cs35l43_private amp[2];
static struct snd_soc_component comp[2]; static struct dapm dapm[2]; static struct snd_soc_dapm_widget wid[2];
static struct kthread_worker worker; static u64 card, reads_at; static bool card_on;
static void reset(void)
{
	memset(&rango_daily, 0, sizeof(rango_daily)); memset(amp, 0, sizeof(amp)); memset(prot, 0, sizeof(prot));
	rango_daily.starter = &worker; kthread_init_work(&rango_daily.start, cs35l43_start_work); head = NULL; stops = stopping = stop_rc = 0; sleeping = false; in_cancel = NULL; start_rc = 0;
	queued = starts = rx_starts = offs = cancels = errors = fires = trips = 0;
	for (int i = 0; i < 2; i++) {
		prot[i].initialized = true; prot[i].spi = i; comp[i].p = &amp[i]; dapm[i].c = &comp[i]; wid[i].dapm = &dapm[i];
		amp[i] = (struct cs35l43_private){ .dev = &dev, .protection = &prot[i], .component = &comp[i], .side = i };
		rango_amps[i] = &amp[i];
	}
	rango_generation.v++;
	now += 1000 * NSEC_PER_MSEC; card_on = false; plays[0] = plays[1] = level_rc = faults = 0; check_ns = 0; in_check = NULL;
	rango_ep1.bound = 0;
}
static u64 bound_(void) { return rango_ep1.bound; }
/* The card: a new stream at its prepare, then a read every 10 ms. */
static void prepare(void)
{
	cs35l43_ep1_begin(++card, 192000); cs35l43_ep1_write(card, now, 1 << 30); reads_at = now; card_on = true;
}
static void feed(void)
{
	while (card_on && reads_at + 10 * NSEC_PER_MSEC <= now) {
		reads_at += 10 * NSEC_PER_MSEC;
		cs35l43_ep1_write(card, reads_at, rango_ep1.written + 1920);
		cs35l43_ep1_read(card, reads_at, rango_ep1.read + 1920);
	}
}
/* A request without a clock point switches the pair off, which is no refusal. */
static int pmu(int i) { int rc = cs35l43_main_amp_event(&wid[i], NULL, SND_SOC_DAPM_POST_PMU); offs = 0; return rc; }
static int pmd(int i) { return cs35l43_main_amp_event(&wid[i], NULL, SND_SOC_DAPM_POST_PMD); }
static void clk(int i) { if (!i) prepare(); assert(!cs35l43_set_tdm_clock(&comp[i], true)); }
static int unclk(int i) { return cs35l43_set_tdm_clock(&comp[i], false); }
static void look(int i)
{
	assert(amp[i].clock_timer.on); amp[i].clock_timer.on = false;
	if (now < amp[i].clock_timer.at) now = amp[i].clock_timer.at;
	feed();
	cs35l43_clock_fire(&amp[i].clock_timer); assert(amp[i].clock_work.pending);
	amp[i].clock_work.pending = false; cs35l43_clock_work(&amp[i].clock_work);
}
static void point(int i)
{
	/* Until it is reached or given up. */
	for (int n = 0; amp[i].clock_timer.on; n++) { assert(n < 300); look(i); }
}
static bool run(void) { return step(); }
static void late_pmu(void) { assert(!pmu(1)); }
static void other_pmd(void) { assert(!pmd(1)); }
static void ready(void) { reset(); clk(0); clk(1); pmu(0); pmu(1); point(0); assert(!queued); point(1); assert(queued == 1 && !starts); }
static void gap(void) { card_on = false; now += 25 * NSEC_PER_MSEC; }
static void other(void) { feed(); prepare(); now += 40 * NSEC_PER_MSEC; feed(); }
static void lost(void) { cs35l43_ep1_fault(card, -EIO); }
static void keep(void) { feed(); }
static void refused(void)
{ assert(!starts && !rx_starts && !plays[0] && !plays[1] && !offs && !faults && !trips && !rango_ep1.bound && !rango_daily.active && !rango_daily.starting && !rango_daily.rx); }
static void short_start(void)
{
	/* 30 ms of reading, seen by the next look. */
	reset(); clk(0); clk(1); pmu(0); pmu(1); u64 edge = amp[0].clock_edge; point(0); point(1);
	assert(amp[0].clock_steady - edge >= 30 * NSEC_PER_MSEC && amp[0].clock_steady - edge <= 35 * NSEC_PER_MSEC);
	assert(run() && starts == 1 && plays[0] == 1 && plays[1] == 1);
	/* No reading: given up after a second, nothing sent, no fault; a new stream starts. */
	reset(); clk(0); clk(1); card_on = false; pmu(0); pmu(1); edge = amp[0].clock_edge; point(0); point(1);
	assert(now - edge >= 1000 * NSEC_PER_MSEC && now - edge <= 1010 * NSEC_PER_MSEC && errors == 2 && !queued); refused();
	unclk(0); unclk(1); faults = offs = 0; clk(0); clk(1); pmu(0); pmu(1); point(0); point(1); assert(run() && starts == 1);
	/* Steady, but the look itself is late. */
	reset(); clk(0); clk(1); pmu(0); pmu(1); now = amp[0].clock_last; look(0); now = amp[1].clock_last; look(1);
	assert(!amp[0].clock_timer.on && !amp[0].clock_ready && errors == 2 && !queued); refused();
	/* R's look between the two stops: the halt is known, no fault. */
	reset(); clk(0); clk(1); assert(!unclk(0)); look(1); assert(!faults && !errors && !amp[1].clock_pending && !amp[1].clock_timer.on);
	assert(!unclk(1) && !faults && !starts);
	/* A generation that ended without a halt stays a fault. */
	reset(); clk(0); clk(1); rango_generation.v++; look(1); assert(faults == 1 && !amp[1].clock_ready);
	/* The generation ends under the lock: assert in atomic64_inc below. */
	/* The stop during the wait, by the clock and by DAPM: at once. */
	reset(); clk(0); clk(1); pmu(0); pmu(1); look(0); look(1); u64 t = now; assert(!unclk(0) && !unclk(1) && now == t);
	assert(!amp[0].clock_timer.on && !amp[1].clock_timer.on && !queued && !faults && !starts);
	reset(); clk(0); clk(1); pmu(0); pmu(1); look(0); assert(!pmd(0)); look(0); look(1); assert(!queued && !faults && !amp[0].clock_timer.on && !amp[1].clock_timer.on);
	/* The checks before PLAY last 20 ms while the reading goes on. */
	ready(); in_check = keep; check_ns = 3 * NSEC_PER_MSEC; assert(run() && starts == 1);
	/* A gap during them: refused, looked at again, then started. */
	ready(); in_check = gap; assert(run()); refused(); assert(!errors && amp[0].clock_pending && !amp[0].clock_ready);
	reads_at = now; card_on = true; t = now; point(0); assert(queued == 2 && now - t >= 30 * NSEC_PER_MSEC); assert(run() && starts == 1);
	/* A second refusal does not move the limit; then the stream stays silent. */
	ready(); in_check = gap; run(); u64 last = amp[0].clock_last; reads_at = now; card_on = true; point(0); in_check = gap; run(); refused();
	assert(amp[0].clock_last == last && amp[0].clock_pending); point(0); refused(); assert(!amp[0].clock_ready && errors == 1 && !run());
	/* Long after the edge the one move is what lets it start at all. */
	reset(); clk(0); clk(1); point(0); point(1); now += 5000 * NSEC_PER_MSEC; feed(); pmu(0); in_check = gap; pmu(1); run(); refused();
	reads_at = now; card_on = true; point(0); assert(run() && starts == 1);
	/* The stop while it is looked at again. */
	ready(); in_check = gap; run(); assert(!unclk(0) && !unclk(1) && !amp[0].clock_timer.on && !faults && !starts);
	/* Another stream, or a fault, during the checks: never bound, no trip. */
	ready(); in_check = other; run(); refused(); assert(errors == 1 && !amp[0].clock_pending);
	ready(); in_check = lost; run(); refused(); assert(errors == 1 && !amp[0].clock_pending);
	/* A check that fails before that is still a fault. */
	ready(); level_rc = -EIO; run(); assert(faults == 1 && !starts && !plays[0]);
	/* The earpiece: the same condition before its power step. */
	reset(); rango_daily.receiver = true; clk(0); clk(1); pmu(0); point(0); in_check = gap; assert(run()); refused();
	reads_at = now; card_on = true; point(0); assert(run() && rx_starts == 1);
}
/* A previous look may be reported only after both clock callbacks. */
static void clock_run(void)
{
    for (int first = 0; first < 2; first++) {
        for (int offset = -1; offset <= 1; offset++) {
            for (int span = -1; span <= 1; span++) {
                for (int bytes = -1; bytes <= 1; bytes++) {
                    reset();
                    prepare();
                    cs35l43_ep1_read(card, now, 480);
                    assert(!cs35l43_set_tdm_clock(&comp[first], true));
                    now += 1000;
                    cs35l43_ep1_read(card, now, 960);
                    assert(!rango_ep1.first_at && !rango_ep1.run);
                    now += 1000;
                    assert(!cs35l43_set_tdm_clock(&comp[1-first], true));
                    u64 edge = now;
                    now += 2500000;
                    cs35l43_ep1_read(card - 1, now, 4096);
                    cs35l43_ep1_read(card, edge + offset, 1440);
                    assert(rango_ep1.read == 1440 && rango_ep1.read_at == edge + offset);
                    assert(rango_ep1.run == (offset >= 0));
                    if (offset < 0) {
                        assert(!rango_ep1.first_at);
                        now += 5000000;
                        cs35l43_ep1_read(card, now, 1920);
                    }
                    u64 start = offset < 0 ? now : edge + offset;
                    u64 base = rango_ep1.read;
                    assert(rango_ep1.first_at == start && rango_ep1.run_from == base);
                    now = start + 7500000;
                    cs35l43_ep1_read(card, now, base + 1440);
                    assert(cs35l43_ep1_ready(&amp[0], false, 0) == -EAGAIN);
                    now = start + 15000000 + span;
                    cs35l43_ep1_read(card, now, base + 2880 + bytes);
                    int expect = span < 0 || bytes < 0 ? -EAGAIN : 0;
                    for (int i = 0; i < 2; i++)
                        assert(cs35l43_ep1_ready(&amp[i], false, 0) == expect);
                    cs35l43_ep1_stopping(card);
                    assert(cs35l43_ep1_ready(&amp[0], true, 0) == -ECANCELED);
                    assert(!rango_ep1.bound);
                }
            }
        }
    }
}

int main(void)
{
    clock_run();
	/* The usual way: both requests first, the second clock point queues. */
	ready(); assert(run() && starts == 1 && rango_daily.active && !run());
	/* Another sync over the running stream queues nothing. */
	assert(!pmu(0) && !rango_daily.start.pending && starts == 1);
	/* The late request: both clock points first; DAPM only queues. */
	reset(); clk(0); clk(1); point(0); point(1); pmu(0); assert(!queued); pmu(1);
	assert(queued == 1 && !starts); assert(run() && starts == 1);
	/* Queued twice before it runs: one start. */
	ready(); assert(!pmu(1) && queued == 1); assert(run() && starts == 1 && !run());
	/* Queued again while active. */
	ready(); run(); in_work = true; cs35l43_start_work(&rango_daily.start); in_work = false; assert(starts == 1);
	/* The stop comes before the worker, by DAPM: nothing starts. */
	ready(); assert(!pmd(0)); assert(stops == 1 && !run() && !starts && !amp[0].amp_requested);
	/* And by the clock: the queued start runs first and does nothing. */
	ready(); assert(!unclk(0)); assert(stops == 1 && !rango_daily.start.pending && !run() && !starts && !amp[0].clock_ready);
	/* The halt is the caller's, once per call; the drain comes before the generation. */
	ready(); run(); u64 g = rango_generation.v; assert(!unclk(0) && stopping == 1 && drained_gen == g && rango_generation.v == g + 1);
	assert(rango_daily.halt.at < rango_daily.halt_queued.at && rango_daily.halt_queued.at < rango_daily.halt_entry.at && !rango_daily.active && offs);
	/* Each caller gets its own result; the second side's stop does not hide it. */
	ready(); run(); stop_rc = -5; assert(unclk(0) == -5); stop_rc = 0; assert(!unclk(1) && stops == 2);
	ready(); run(); stop_rc = -5; assert(pmd(0) == -5); stop_rc = 0; assert(!pmd(1) && stops == 2);
	/* Two callers at once, a start queued before them: in order, all done. */
	ready(); in_cancel = other_pmd; assert(!unclk(0)); assert(stops == 2 && !head && !starts && !rango_daily.active && !amp[1].amp_requested);
	ready(); run(); in_cancel = other_pmd; assert(!unclk(0)); assert(stops == 2 && !head && starts == 1 && !rango_daily.active);
	/* Asleep: the stop still ends, and reports it to DAPM only. */
	ready(); run(); sleeping = true; assert(pmd(0) == -EBUSY && !unclk(0) && !amp[0].clock_stopping && !prot[0].tdm_running);
	/* A request arriving while the clock stop cancels: refused at the queue. */
	ready(); in_cancel = late_pmu; assert(!unclk(0)); assert(!rango_daily.start.pending && queued == 1 && !run());
	assert(!unclk(1) && !run() && !starts);
	/* A left-over work after a halt, and of another stream. */
	ready(); cs35l43_daily_halt(NULL); assert(run() && !starts && !stops);
	ready(); rango_generation.v++; assert(run() && !starts);
	ready(); rango_daily.start_gen--; assert(run() && !starts);
	/* A repeated halt keeps the first mark; a new stream takes a new one. */
	ready(); run(); pmd(0); u64 first = rango_daily.halt.at; pmd(1); unclk(0); unclk(1); assert(rango_daily.halt.at == first && rango_daily.halt_call.at < first);
	clk(0); clk(1); assert(!rango_daily.halted); pmu(0); pmu(1); point(0); point(1);
	assert(run() && starts == 2); pmd(0); assert(rango_daily.halt.at > first);
	/* A missing side, either one: no start, no queue. */
	ready(); rango_amps[0] = NULL; assert(run() && !starts);
	ready(); rango_amps[1] = NULL; assert(run() && !starts && errors == 1);
	reset(); clk(0); clk(1); pmu(0); pmu(1); point(0); rango_amps[0] = NULL; point(1); assert(!queued && !starts);
	/* Sleep: the queued work returns. */
	ready(); sleeping = true; assert(run() && !starts && !errors);
	/* A condition that changed since: the work checks again, and reports it. */
	ready(); amp[1].amp_powered = true; assert(run() && !starts && errors == 1 && offs);
	ready(); amp[1].clock_ready = false; assert(run() && !starts && !errors);
	/* A failed start is reported by the work and leaves no second one. */
	ready(); start_rc = -110; assert(run() && starts == 1 && errors == 1 && !run());
	/* Earpiece: the left side alone, the same queue. */
	reset(); rango_daily.receiver = true; clk(0); clk(1); pmu(0); point(1); assert(!queued); point(0);
	assert(queued == 1 && !rx_starts); assert(run() && rx_starts == 1 && !starts);
	reset(); rango_daily.receiver = true; clk(0); clk(1); pmu(0); point(0); assert(queued == 1);
	assert(pmu(1) == -EPERM); assert(run() && !rx_starts);
	/* The right side's end over an earpiece stream: a fault in place, no halt. */
	reset(); rango_daily.receiver = true; clk(0); clk(1); pmu(0); point(0); run(); assert(rx_starts == 1);
	assert(pmd(1) == -EPERM && trips == 1 && !stops && !rango_daily.halted);
	assert(!pmd(0) && stops == 1 && !rango_daily.active);
	/* A halt ends a start's reads, before and after the arm, never a guard's. */
	reset(); armed_ = true; rango_daily.starting = true; assert(!cs35l43_trial_valid(0));
	cs35l43_daily_halt(NULL); assert(cs35l43_trial_valid(0) == -ECANCELED);
	rango_daily.prearm = true; assert(cs35l43_trial_valid(0) == -ECANCELED); rango_daily.prearm = false;
	rango_daily.starting = false; assert(!cs35l43_trial_valid(0));
	stream_rc = -EIO; rango_daily.starting = true; assert(cs35l43_trial_valid(0) == -EIO); stream_rc = 0;
	short_start();
	for (int j=1; j<=5; j++) {
		ready(); inject=j;
		assert(run() && plays[0]==1 && plays[1]==(j==5) && !starts && faults);
		assert(rango_daily.played == (j<=2 ? 0 : 1));
		inject=stream_rc=0;
	}
	ready(); rango_daily.was_warm=true; assert(run() && starts && rango_daily.played==3);

    for (int j=6; j<=11; j++) {
        ready(); inject=j;
        assert(run() && !starts && faults && stage==(j<8 ? j-5 : j-2));
        assert(rango_daily.played == (j<8 ? 0 : 3));
        inject=0;
    }
    ready(); inject=12;
    assert(run() && plays[0] && plays[1] && !starts && rango_daily.cancelled && stage==9);
    inject=0;
    for (int j=-1;j<=1;j++) {
        ready(); feed(); card_on=false;
        now=rango_ep1.read_at+10000000+j;
        assert(run());
        if (j<0) assert(starts && stage==9);
        else {
            refused();
            assert(amp[0].clock_pending);
            card_on=true; point(0);
            assert(run() && starts && stage==9);
        }
        ready(); feed(); card_on=false;
        now=rango_ep1.read_at+5000000;
        write_ns=15000000+j;
        assert(run() && plays[0]);
        assert((j<0 && plays[1] && starts) || (j>=0 && !plays[1] && !starts && faults));
        write_ns=0;
        ready(); feed(); card_on=false;
        rango_ep1.written_at=now-90000000-j;
        assert(run());
        if (j<0) assert(starts);
        else refused();
    }

    for (int warm=0; warm<=1; warm++) {
        ready(); rango_daily.was_warm=warm;
        cs35l43_ep1_stopping(0);
        cs35l43_ep1_stopping(card-1);
        assert(run() && starts && plays[1]);
        ready(); rango_daily.was_warm=warm;
        cs35l43_ep1_stopping(card);
        assert(run() && !starts && !plays[0] && !plays[1] && !faults && rango_daily.cancelled);
        ready(); rango_daily.was_warm=warm;
        assert(run() && starts);
        cs35l43_ep1_stopping(card);
        assert(!cs35l43_ep1_check());
        now += 20 * NSEC_PER_MSEC;
        assert(cs35l43_ep1_check() == -ENODATA);
    }
    puts("START_TEST=PASS"); return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "t.c"
    src.write_text(HARNESS + limits + state + "\n".join(fn(n) for n in EP1) + STOP + codec[codec.index("#define cs35l43_daily_step(expr)"):codec.index("\n})", codec.index("#define cs35l43_daily_step(expr)"))+3] + "\n" + "\n".join(fn(n) for n in NAMES) + MAIN)
    for cc in ("gcc", "clang"):
        exe = Path(tmp) / cc
        subprocess.run([cc, "-std=gnu11", "-Wall", "-Wno-unused", "-fsanitize=address,undefined", "-fno-sanitize-recover",
                        "-o", exe, src], check=True)
        subprocess.run([exe], check=True)
