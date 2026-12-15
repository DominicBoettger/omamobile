#!/usr/bin/env python3
"""The real EP1 functions of cs35l43.c and lga-aoc-audio.c on a simulated ring.
Usage: test-ep1-counter.py <linux tree>"""
import re, subprocess, sys, tempfile
from pathlib import Path
tree = Path(sys.argv[1])
codec = (tree / "sound/soc/codecs/cs35l43.c").read_text()
card = (tree / "sound/soc/google/lga-aoc-audio.c").read_text()
def fn(s, name):
    m = [x for x in re.finditer(rf"^(?:static )?[a-z][\w ]*[ *]{name}\([^;{{}}]*\)\n\{{", s, re.M)]
    assert len(m) == 1, (name, len(m))
    return s[m[0].start():s.index("\n}\n", m[0].start()) + 3] + "\n"
def de(name): return re.search(rf"^#define {name}\s.*$", codec, re.M)[0] + "\n"
ep1 = codec[:codec.index("} rango_ep1;")]; ep1 = ep1[ep1.rindex("static struct {"):] + "} rango_ep1;\n"
H = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
typedef uint64_t u64; typedef uint32_t u32; typedef uint8_t u8; typedef int raw_spinlock_t;
#define NSEC_PER_MSEC 1000000ULL
#define NSEC_PER_SEC 1000000000ULL
#define NSEC_PER_USEC 1000ULL
#define max(a, b) ((a) > (b) ? (a) : (b))
#define READ_ONCE(x) (x)
#define EXPORT_SYMBOL_GPL(x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define BIT(n) (1u << (n))
#define lockdep_assert_held(l) assert((l)->held)
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#include <stddef.h>
struct mutex { int held; };
static void mutex_lock(struct mutex *m) { assert(!m->held); m->held = 1; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held = 0; }
static void free_(struct mutex **m) { if (*m) mutex_unlock(*m); }
static struct mutex *take_(struct mutex *m) { mutex_lock(m); return m; }
/* guard(x)(&l) and scoped_guard(x, &l): a mutex for real, a spinlock as nothing (one thread). */
#define G_mutex(l) take_(l)
#define G_raw_spinlock_irqsave(l) ((void)(l), (struct mutex *)NULL)
#define CAT_(a, b) a##b
#define CAT(a, b) CAT_(a, b)
#define guard(k) __attribute__((cleanup(free_))) struct mutex *CAT(g_, __LINE__) = G_##k
#define scoped_guard(k, l) for (struct mutex *s_ __attribute__((cleanup(free_))) = G_##k(l), *o_ = (struct mutex *)1; o_; o_ = NULL)
#define preempt_disable() ((void)0)
#define preempt_enable() ((void)0)
#define raw_spin_lock_irqsave(l, f) ((void)(f = 0))
#define raw_spin_unlock_irqrestore(l, f) ((void)(f))
static u64 now; static u64 ktime_get_boottime_ns(void) { return now; }
struct kthread_work { int pending, runs; void (*fn)(struct kthread_work *); };
struct work_struct { int x; };
struct cs35l43_mark { u64 at; };
static struct cs35l43_mark cs35l43_mark_now(void) { return (struct cs35l43_mark){ now }; }
static struct { struct mutex gate, setup; bool halted, cancelled, ended, starting, active, rx, was_warm; int live, starter; unsigned played; u64 gen, ticks; struct cs35l43_mark halt_call, halt, halt_queued, halt_entry; } rango_daily;
#undef atomic_read
#define atomic_set(a, v) (*(a) = (v))
static struct mutex rango_lock;
static int faults, queued, stopping, offs, off_fault, renews, pair_stops, drains;
static void kthread_queue_work(int w, struct kthread_work *k) { assert(!rango_daily.gate.held); if (!k->pending) { k->pending = 1; queued++; } }
static void cs35l43_cutoff_stopping(u64 s) { stopping++; }
#define CS35L43_STOP_NS (30 * NSEC_PER_MSEC)
#define CS35L43_GUARD_SPAN_NS (100 * NSEC_PER_MSEC)
struct prot { bool error; };
struct cs35l43_private { struct prot *protection; };
static struct prot P[2]; static struct cs35l43_private amps[2] = { { &P[0] }, { &P[1] } }; static struct cs35l43_private *rango_amps[2] = { &amps[0], &amps[1] };
struct cs35l43_trial { bool armed; };
static void prot_error(struct prot *p, int r) { p->error = true; }
static int trips, ends; static const char *why; static void cs35l43_ep1_end(void);
static void cs35l43_cutoff_trip(const char *w) { trips++; why = w; }
static int lga_aoc_losses;
#define atomic_read(a) (*(a))
struct rt_mutex { int held; };
static void rt_mutex_lock(struct rt_mutex *m) { assert(!m->held); m->held = 1; }
static void rt_mutex_unlock(struct rt_mutex *m) { assert(m->held); m->held = 0; }
#define wake_up(w) ((void)(w))
#ifndef READ_ONCE
#define READ_ONCE(x) (x)
#endif
struct runtime { void *dma_area; }; struct substream { struct runtime *runtime; };
struct lga_aoc_audio { void *aoc_dev, *dev; bool pb_unmuted; };
struct lga_aoc_stream { struct lga_aoc_audio *audio; struct substream *substream; struct { int index; } svc; u64 published, ep1_epoch; struct rt_mutex ep1_lock; int ep1_wq; bool ep1_on; int ep1_losses; u32 ep1_rd, rd_last; u64 ep1_read, ep1_looked; };
/* The ring: rx and tx run freely; the AoC takes a chunk every 10 ms while there is data. */
#define CHUNK 1920u
static u32 rx, tx; static bool online = true, alive = true; static u64 next_read, last_real; static u64 jit, rnd = 1;
static u64 rr(u64 n) { rnd = rnd * 6364136223846793005ULL + 1442695040888963407ULL; return n ? (rnd >> 33) % n : 0; }
static void aoc_to(u64 t)
{ while (next_read <= t) { u32 n = tx - rx; if (n > CHUNK) n = CHUNK; if (alive && n) { rx += n; last_real = next_read; } next_read += 10000000 + rr(jit) - jit / 2; } }
enum { LGA_AOC_DIR_DOWN };
static int lga_aoc_ipc_ring_read_count(void *d, int i, int dir, u32 *c) { if (!online) return -ENODEV; aoc_to(now); *c = rx; return 0; }
'''
S = r'''
static int bus; static int cs35l43_ep1_check(void) { return cs35l43_ep1_validate(false); }
static int cs35l43_guard_check(u64 *b) { *b = now; return cs35l43_ep1_check() ?: bus; }
static int cs35l43_cutoff_renew(u64 g, u64 b, u64 s) { renews++; return 0; }
static void cs35l43_daily_fault(int e) { faults++; rango_daily.live = 0; }
static int cs35l43_pair_off(struct cs35l43_private *a, int f) { assert(rango_lock.held); offs++; off_fault = f; return f; }
static int cs35l43_daily_stop(struct cs35l43_private *a, int f) { assert(rango_lock.held && rango_daily.halted); rango_daily.active = false; rango_ep1.bound = 0; pair_stops++; off_fault = f; return f; }
static int cs35l43_pair_stop(struct cs35l43_private *a, int f) { return rango_daily.active ? cs35l43_daily_stop(a, f) : cs35l43_pair_off(a, f); }
static bool cs35l43_stop_requested(void) { return rango_ep1.stopping; }
static int cs35l43_abort_finish(void) { return 0; }
static void cs35l43_ep1_unbind(void) { rango_ep1.bound = 0; }
static void cs35l43_report_flush(void *a, void *t, bool c) {}
static void cs35l43_daily_drain(void) { drains++; }
struct cs35l43_stop { struct kthread_work work; struct cs35l43_private *amp; struct cs35l43_mark queued; int ret; };
static struct cs35l43_stop rango_end;
'''
M = r'''
static char area[1 << 20]; static struct runtime rt_ = { area }; static struct substream sub_ = { &rt_ };
static struct lga_aoc_audio A = { .pb_unmuted = true }; static struct lga_aoc_stream st = { .audio = &A, .substream = &sub_ };
/* lga_aoc_publish() itself; @wgap passes inside its write. */
static u64 wgap; static int writes, refused;
static ssize_t lga_aoc_ipc_write(void *d, int i, const void *f, size_t n) { writes++; tx += n; now += wgap; aoc_to(now); return n; }
static void lga_aoc_ep1_fault(struct lga_aoc_stream *s, int e) { cs35l43_ep1_fault(s->ep1_epoch, e); }
#define dev_err_ratelimited(...) ((void)0)
static int lga_aoc_publish(struct lga_aoc_stream *st, size_t pos, size_t bytes);
static void publish(u32 n, u64 gap) { wgap = gap; int e = lga_aoc_publish(&st, 0, n); assert(!e || (e == -EPIPE && rango_ep1.ended)); refused += !!e; }
static void drain_(void) { if (rango_end.work.pending) { rango_end.work.pending = 0; cs35l43_end_work(&rango_end.work); } }
static void stream(u64 epoch, u32 wrote, u32 read, u64 age)
{
	now += 1000000000; memset(&rango_daily, 0, sizeof(rango_daily)); memset(P, 0, sizeof(P)); bus = trips = faults = queued = stopping = offs = off_fault = renews = pair_stops = drains = 0; rango_end.work.pending = 0;
	cs35l43_ep1_begin(epoch, 192000); cs35l43_ep1_write(epoch, now - age - 1000000, wrote); cs35l43_ep1_read(epoch, now - age, read);
	rango_ep1.bound = epoch; rango_daily.live = 1; rango_daily.active = true;
}
/* The end of the data against the real guard work, stop and failed start. */
static void endings(void)
{
	static u64 e = 1000000; struct cs35l43_trial t = { 0 }; int r;
	stream(++e, 9600, 9600, 14000000); cs35l43_guard_work(NULL); assert(renews == 1 && !faults && !queued);
	stream(++e, 9600, 9600, 15000000); cs35l43_guard_work(NULL); assert(!renews && !faults && !trips && queued == 1 && rango_daily.halted && stopping == 1);
	/* Refilled late, after the decision: neither renewed nor a trip, whoever looks; one stop only. */
	cs35l43_ep1_write(e, now, 19200); assert(cs35l43_ep1_ended(e) && cs35l43_ep1_validate(true) == -ESTRPIPE); now += 30000000;
	cs35l43_ep1_idle(e, now); assert(!trips && queued == 1); drain_(); assert(pair_stops == 1 && !off_fault && !rango_daily.active);
	/* The card's late data: refused as an underrun, not written, no fault. */
	st.ep1_epoch = e; { int w = writes; u64 p = st.published; assert(lga_aoc_publish(&st, 0, 1920) == -EPIPE && writes == w && st.published == p && !rango_ep1.error && !trips); }
	/* Then the card's own stop: the pair is off already. */
	mutex_lock(&rango_lock); assert(!cs35l43_pair_stop(rango_amps[0], 0) && offs == 1); mutex_unlock(&rango_lock);
	cs35l43_ep1_begin(++e, 192000); assert(!cs35l43_ep1_ended(e) && !cs35l43_ep1_ended(e - 1));
	/* The client writes before anyone looked: the write itself finds the end, to the nanosecond. */
	for (int d = -1; d <= 1; d++) {
		stream(++e, 9600, 9600, 15000000 + d); st.ep1_epoch = e; st.published = 9600; wgap = 0; int w = writes;
		r = lga_aoc_publish(&st, 0, 1920); assert(!trips && !faults && !rango_ep1.error);
		if (d < 0) assert(!r && writes == w + 1 && st.published == 11520 && !queued && !rango_daily.halted && !cs35l43_ep1_validate(false));
		else assert(r == -EPIPE && writes == w && st.published == 9600 && queued == 1 && rango_daily.halted && cs35l43_ep1_validate(false) == -ESTRPIPE);
	}
	/* Data left, however old, or a stream not bound yet: the write goes out. */
	stream(++e, 9600, 4800, 19000000); st.ep1_epoch = e; st.published = 9600; assert(!lga_aoc_publish(&st, 0, 1920) && !queued);
	stream(++e, 9600, 9600, 19000000); rango_ep1.bound = 0; st.ep1_epoch = e; st.published = 9600; assert(!lga_aoc_publish(&st, 0, 1920) && !queued);
	/* One stop only, also while it already runs with the pair still bound. */
	stream(++e, 9600, 9600, 16000000); cs35l43_ep1_idle(e, now); rango_end.work.pending = 0; cs35l43_ep1_idle(e, now + 1000000); assert(queued == 1 && !trips);
	/* An older pass that met the end does not excuse a bus error. */
	stream(++e, 9600, 4800, 5000000); rango_daily.ended = true; bus = -ESTRPIPE; cs35l43_guard_work(NULL); assert(faults == 1 && !queued);
	/* Refilled before anyone looked: then it is a plain underrun of the client. */
	stream(++e, 9600, 9600, 14900000); cs35l43_ep1_write(e, now, 19200); assert(!cs35l43_ep1_validate(false)); cs35l43_ep1_idle(e, now); assert(!trips && !queued);
	/* The reader first, then a guard work that was already on its way. */
	stream(++e, 9600, 9600, 16000000); cs35l43_ep1_idle(e, now); assert(queued == 1 && rango_daily.halted && !rango_daily.live); cs35l43_guard_work(NULL); assert(!faults && !renews && queued == 1);
	/* The same number from the bus is a fault, also with the end found by the reader. */
	stream(++e, 9600, 4800, 5000000); bus = -ESTRPIPE; cs35l43_guard_work(NULL); assert(faults == 1 && !queued);
	stream(++e, 9600, 4800, 5000000); rango_ep1.error = -ESTRPIPE; cs35l43_guard_work(NULL); assert(faults == 1 && !queued);
	/* Data left and 20 ms: a fault, as ever. */
	stream(++e, 9600, 4800, 20000000); cs35l43_guard_work(NULL); assert(faults == 1); stream(++e, 9600, 4800, 20000000); cs35l43_ep1_idle(e, now); assert(trips == 1);
	for (int armed = 0; armed < 2; armed++) {
		t.armed = armed;
		/* The reader finds the end in the middle of a start: its halt refuses the next step, its stop and the card's own come after. */
		stream(++e, 9600, 9600, 15000000); rango_daily.starting = true; cs35l43_ep1_idle(e, now); assert(queued == 1 && rango_daily.halted); rango_daily.cancelled = true;
		mutex_lock(&rango_lock); r = cs35l43_start_failed(rango_amps[0], &t, -ECANCELED); mutex_unlock(&rango_lock); assert(!r && !off_fault && !trips && !faults);
		rango_daily.active = false; { int o = offs, q = pair_stops; drain_(); assert(offs == o && pair_stops == q); mutex_lock(&rango_lock); assert(!cs35l43_pair_stop(rango_amps[0], 0) && offs == o + 1 && pair_stops == q); mutex_unlock(&rango_lock); } assert(!trips && !faults && !P[0].error);
		/* A start that meets the end: a controlled stop, with no halt from anyone else. */
		stream(++e, 9600, 9600, 21000000); r = cs35l43_ep1_validate(true); assert(r == -ESTRPIPE); mutex_lock(&rango_lock); r = cs35l43_start_failed(rango_amps[0], &t, r); mutex_unlock(&rango_lock);
		assert(!r && !off_fault && rango_daily.halted && stopping && !P[0].error && (armed ? pair_stops : offs) == 1);
		/* The same number from the bus, halted or not: a fault. */
		for (int h = 0; h < 2; h++) { stream(++e, 9600, 4800, 5000000); rango_daily.halted = h || armed; mutex_lock(&rango_lock); r = cs35l43_start_failed(rango_amps[0], &t, -ESTRPIPE); mutex_unlock(&rango_lock); assert(r == -ESTRPIPE && off_fault == -ESTRPIPE); }
	}
	memset(&rango_daily, 0, sizeof(rango_daily)); rango_end.work.pending = 0; trips = 0; puts("ENDINGS PASS");
}
static void bind(void) { rango_ep1.bound = rango_ep1.epoch; }
struct res { int trip, end, err; u64 at; };
/*
 * Looks every 2.5 ms, checks every 20 ms, a client that refills after each chunk until
 * @lock. From then on the stopping thread is away; its halt comes at @halt.
 */
static struct res run(u64 phase, u64 j, u32 base, u32 fill, u64 lock, u64 halt, u64 dead, int loss, u64 len, u64 pub_gap)
{
	static u64 epoch = 2000000; struct res r = { 0 }; u64 t0;
	rango_daily.halted = false; rango_end.work.pending = 0; queued = 0; trips = ends = 0; online = alive = true; jit = j;
	now += 1000000000; t0 = now; rx = tx = base; next_read = t0 + 1000000; st.rd_last = rx; st.published = 0; st.ep1_epoch = ++epoch;
	st.ep1_losses = lga_aoc_losses; st.ep1_rd = st.rd_last; st.ep1_read = 0; cs35l43_ep1_begin(epoch, 192000);
	lga_aoc_ep1_watch(&st, true); publish(fill, pub_gap); assert(!rango_ep1.error);
	u64 look = t0 + 2500000, tick = t0 + 60000000 + phase; u32 seen = rx; bool bound = false;
	for (; now < t0 + len;) {
		u64 t = look < tick ? look : tick; if (t > now) now = t; aoc_to(now);
		if (!bound && now > t0 + 59000000) { bind(); bound = true; assert(!cs35l43_ep1_validate(false)); }
		if (dead && now >= t0 + dead && alive) { aoc_to(t0 + dead); alive = false; if (loss == 3) rx += 20 * CHUNK; else if (loss) { lga_aoc_losses++; if (loss == 1) online = false; else { rx = 0; tx = fill; alive = true; } } }
		if (halt && now >= t0 + halt && !rango_daily.halted) { rango_daily.halted = true; break; }
		if (t == look) { lga_aoc_ep1_look(&st); /* never fresher than the real read */ assert(rango_ep1.read_at <= last_real); look = now + 2500000 + rr(100000); }
		else { int e = rango_daily.halted ? 0 : cs35l43_ep1_validate(false); if (e && e != -ESTRPIPE) { r.err = e; trips++; } tick += 20000000; }
		if (!lock || now < t0 + lock) { if (rx != seen && alive) { u32 n = rx - seen; seen = rx; publish(n, pub_gap); } }
		ends = queued; if (trips || ends) { r.at = now - t0; break; }
	}
	r.trip = trips; r.end = ends; lga_aoc_ep1_watch(&st, false); rango_ep1.bound = 0; return r;
}
int main(void)
{
	endings();
	u64 n = 0, worst = 0, oldest = 0; int c[4] = { 0 };
	static const u32 bases[] = { 0, 7, 0u - 4 * CHUNK, 0u - 21 * CHUNK - 8, 0u - 12 * CHUNK };
	for (u64 ph = 0; ph < 20000000; ph += 500000) for (u64 j = 0; j <= 4000000; j += 2000000) for (int b = 0; b < 5; b++) for (u32 k = 1; k <= 8; k++) {
		u32 fill = k * CHUNK; struct res r;
		/* Plays on: no trip, no end. A ring of one chunk has nothing in reserve. */
		if (k > 1) { r = run(ph, j, bases[b], fill, 0, 0, 0, 0, 400000000, b == 1 ? 300000 : 0); n++; assert(!r.trip && !r.end); if (rango_ep1.oldest > oldest) oldest = rango_ep1.oldest; }
		/* A stop without a CPU: never a trip, whatever is left in the ring. */
		for (u64 away = 5000000; away <= 250000000; away *= 3) { r = run(ph, j, bases[b], fill, 100000000, 100000000 + away, 0, 0, 500000000, 0); n++; if (r.trip) { printf("STOP trip k=%u b=%d ph=%llu j=%llu away=%llu at=%llu us err=%d ep1=%d why=%s read=%llu written=%llu read_at=%lld written_at=%lld now\n", k, b, (unsigned long long)ph, (unsigned long long)j, (unsigned long long)away, (unsigned long long)r.at/1000, r.err, rango_ep1.error, why, (unsigned long long)rango_ep1.read, (unsigned long long)rango_ep1.written, (long long)(rango_ep1.read_at - now), (long long)(rango_ep1.written_at - now)); return 1; } c[0] += r.end; if (away > 120000000) assert(r.end); }
		/* The AoC dies or is lost, with data left: a trip, soon. */
		if (k > 2) for (int l = 0; l < 4; l++) { r = run(ph, j, bases[b], fill, 0, 0, 100000000 + ph / 3, l, 400000000, 0); n++; if (!r.trip || r.end) { printf("loss=%d k=%u b=%d trip=%d end=%d err=%d\n", l, k, b, r.trip, r.end, r.err); return 1; } u64 d = r.at - 100000000 - ph / 3; if (l) assert(d <= 2700000); if (d > worst) worst = d; c[1 + (l > 0)]++; }
	}
	assert(worst <= 23000000);
	printf("COUNTER runs=%llu ends=%d dead_trips=%d lost_trips=%d dead_to_trip_max=%llu us oldest_passed=%llu us PASS\n", (unsigned long long)n, c[0], c[1], c[2], (unsigned long long)worst / 1000, (unsigned long long)oldest / 1000);
	return 0;
}
'''
C = ["cs35l43_ep1_begin", "cs35l43_ep1_error", "cs35l43_ep1_run", "cs35l43_ep1_advance", "cs35l43_ep1_read", "cs35l43_ep1_at_end", "cs35l43_ep1_ended", "cs35l43_ep1_idle", "cs35l43_ep1_write", "cs35l43_ep1_fault", "cs35l43_ep1_validate"]
src = H + "".join(map(de, ["CS35L43_EP1_READ_NS", "CS35L43_EP1_WRITE_NS", "CS35L43_EP1_END_NS"])) + ep1 + "".join(fn(codec, n) for n in C) + S + "".join(fn(codec, n) for n in ["cs35l43_daily_halt", "cs35l43_ep1_end", "cs35l43_start_failed", "cs35l43_stop_enter", "cs35l43_end_work", "cs35l43_guard_work"]) + fn(card, "lga_aoc_ep1_watch") + fn(card, "lga_aoc_ep1_look") + M + fn(card, "lga_aoc_publish")
with tempfile.TemporaryDirectory() as tmp:
    f = Path(tmp) / "t.c"; f.write_text(src)
    for cc in ("gcc", "clang"):
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wno-unused", "-fsanitize=address,undefined", "-fno-sanitize-recover", "-o", f"{tmp}/{cc}", f], check=True)
        print(cc, end=" ", flush=True); r = subprocess.run([f"{tmp}/{cc}"])
        if r.returncode: sys.exit(r.returncode)
