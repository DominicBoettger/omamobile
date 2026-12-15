#!/usr/bin/env python3
"""Host test of PLAY and PAUSE from the real cs35l43 protection sources.

Compiles prot_command() with prot_before_play(), prot_window_read(),
prot_play_state(), prot_pause_poll(), prot_preloaded() and prot_error()
against a model of the DSP mailbox (CLOCK_OK, AUDIO_STATE, LAST_CMD and
DSP EN, with scripted answers to PLAY and PAUSE) and checks:
- cold PLAY: pre READY/0, WAITING after PLAY and after the delta, warm=0;
- a cold side answering RUNNING is refused, and the refusal is sticky in
  p->error: a clean PAUSE afterwards does not clear it and the next PLAY
  is refused before its mailbox write;
- a rested side (pre READY/PAUSE) may answer RUNNING, warm=1; never back
  from RUNNING to WAITING; RAMPDOWN or AUX never accepted after PLAY;
- pre state/last must match rested exactly (rested with LAST 0, or not
  rested with LAST PAUSE, is refused);
- PLAY clears rested; the trace is fresh per PLAY and carries its result;
- a refused earpiece request before the cold and before the warm PLAY
  changes nothing: both speaker streams run as without it;
- PAUSE: RAMPDOWN polled to READY inside 5 ms after the sent command
  (4999999 ns accepted, 5000000 late), READY back to RAMPDOWN impossible,
  a timeout keeps its reads and its error.
gcc and clang, ASan and UBSan.

The recovery cases also exercise cancellation before arm, per-side
PAUSE verification and the following PLAY. This fixture has no hardware
access and does not model firmware timing or electrical protection.

Usage: test-recovery.py <linux tree>
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

linux = Path(sys.argv[1])
prot = (linux / 'sound/soc/codecs/cs35l43-protect.h').read_text()
codec = (linux / 'sound/soc/codecs/cs35l43.c').read_text()


def fn(src, head):
    a = src.index(head)
    a = src.rindex('\n', 0, a) + 1
    return src[a:src.index('\n}\n', a) + 3] + '\n'


def block(src, head, end):
    a = src.index(head)
    return src[a:src.index(end, a) + len(end)] + '\n'


HARNESS = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t u64;
typedef uint32_t u32;
typedef uint32_t __be32;
#define U32_MAX 0xffffffffu
#define BIT(n) (1u << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define NSEC_PER_MSEC 1000000ULL
#define WRITE_ONCE(x, v) ((x) = (v))
#define READ_ONCE(x) (x)
#define be32_to_cpu(x) (x)
#define lockdep_assert_held(l) ((void)(l))
#define CS35L43_MBOX_CMD_AUDIO_PLAY	0x0B000001
#define CS35L43_MBOX_CMD_AUDIO_PAUSE	0x0B000002
#define CS35L43_AUDIO_STATE_READY	0
#define CS35L43_AUDIO_STATE_WAITING	1
#define CS35L43_AUDIO_STATE_RUNNING	2
#define CS35L43_AUDIO_STATE_RAMPDOWN	6
#define CS35L43_DSP_VIRTUAL1_MBOX_1	0x11020
#define CS35L43_GLOBAL_ENABLES		0x2014
#define CS35L43_BLOCK_ENABLES		0x2018
#define CS35L43_AMP_EN_MASK		1
#define CS35L43_REFCLK_INPUT		0x2c04
#define CS35L43_FS_MON_0		0x2d10
#define CS35L43_IRQ1_STS_2		0x10090
#define CS35L43_TDM0_REF		0x25
#define CS35L43_TDM0_MON		0x145008

static int rango_lock;
static struct { long long v; } rango_generation;
#define atomic64_read(a) ((a)->v)

/* Time: every call advances 1 us; usleep_range() its lower bound. */
static u64 now_ns = 1000000;
static u64 ktime_get_boottime_ns(void) { return now_ns += 1000; }
static u64 sleep_extra;
static void usleep_range(unsigned long lo, unsigned long hi) { now_ns += lo * 1000ULL + sleep_extra; }

struct regmap { int dsp; };
static struct regmap codec_map = { 0 }, dsp_map = { 1 };

/* The DSP model. */
static u32 clock_ok = 1, state, last, en = 1;
static u32 play_answer[4], n_play;		/* states after PLAY, per read */
static u32 pause_answer[8], n_pause, i_pause;	/* states after PAUSE, per read */
static unsigned int i_play, mbox_writes;
static int fail_pause_read = -1;

static int regmap_write(struct regmap *m, unsigned int reg, u32 v)
{
	assert(m->dsp && reg == CS35L43_DSP_VIRTUAL1_MBOX_1);
	mbox_writes++;
	if (v == CS35L43_MBOX_CMD_AUDIO_PLAY) {
		last = 1;
		i_play = 0;
		state = play_answer[0];
	} else {
		assert(v == CS35L43_MBOX_CMD_AUDIO_PAUSE);
		last = 2;
		i_pause = 0;
	}
	return 0;
}
static int regmap_read(struct regmap *m, unsigned int reg, u32 *v)
{
	assert(m->dsp);
	if (reg == 0x02801030) {
		*v = en;
		return 0;
	}
	assert(reg == 0x280105c);
	if ((int)i_pause == fail_pause_read)
		return -EIO;
	state = pause_answer[i_pause < n_pause ? i_pause : n_pause - 1];
	i_pause++;
	*v = state;
	return 0;
}
static int regmap_read_bypassed(struct regmap *m, unsigned int reg, u32 *v)
{
	if (m->dsp)
		return regmap_read(m, reg, v);
	*v = reg == CS35L43_REFCLK_INPUT ? CS35L43_TDM0_REF : 7;
	return 0;
}
static int regmap_raw_read(struct regmap *m, unsigned int reg, void *buf, size_t len)
{
	u32 *w = buf;

	assert(m->dsp && reg == 0x02801058 && len == 12);
	if (last == 1 && n_play) {
		state = play_answer[i_play < n_play ? i_play : n_play - 1];
		i_play++;
	}
	w[0] = clock_ok;
	w[1] = state;
	w[2] = last;
	return 0;
}

struct device { int x; };
struct firmware { int x; };
struct spi_device { int x; };
struct cs_dsp { struct regmap *regmap; bool booted, running; };
static int errs;
#define dev_err(d, ...) (errs++)
'''

TAIL = r'''
struct cs35l43_private {
	struct regmap *regmap;
	struct cs35l43_protection *protection;
	struct device *dev;
};
static int prot_expect(struct regmap *m, unsigned int reg, u32 mask, u32 val)
{
	if (m->dsp)
		return 0;	/* GLOBAL and AMP EN off before PLAY */
	return 0;
}
static int prot_route(struct cs35l43_private *a) { return 0; }
static int prot_live(struct cs35l43_protection *p) { return 0; }
enum prot_op { PROT_WRITE, PROT_VERIFY, PROT_VALIDATE };
static int coeffs;
static int prot_coeff(struct cs_dsp *d, const struct firmware *f, bool delta, enum prot_op op)
{
	coeffs++;
	return 0;
}
'''

parts = [HARNESS,
         block(prot, 'struct prot_window {', '};'),
         block(prot, 'struct prot_trace {', '};'),
         block(prot, 'struct cs35l43_protection {', '\n};'),
         TAIL,
         fn(prot, 'static int prot_error(struct cs35l43_protection *a, int ret)'),
         fn(prot, 'static int prot_preloaded(struct cs35l43_protection *p)'),
         fn(prot, 'static int prot_window_read(struct cs35l43_protection *p, struct prot_window *w)')]
a = prot.index('/*\n * PLAY\'s first answer')
parts.append(prot[a:prot.index('static int prot_before_play(', a)])
parts.append(fn(prot, 'static int prot_before_play(struct cs35l43_private *amp)'))
a = prot.index('/*\n * PAUSE outside the paired stop')
parts.append(prot[a:prot.index('static int prot_pause_poll(', a)])
parts.append(fn(prot, 'static int prot_pause_poll(struct cs35l43_protection *p, u32 *state)'))
parts.append('static int cs35l43_play_permitted(void) { return 0; }')
parts.append(prot[prot.index('static int prot_play_error('):prot.index('static int prot_command_run(')])
parts.append(fn(prot, 'static int prot_command_run(struct cs35l43_private *amp, bool play)'))
parts.append(fn(prot, 'static int prot_command(struct cs35l43_private *amp, bool play)'))

# The real control put; everything behind its refusal aborts.
EARPIECE = r'''
struct snd_ctl_elem_value { struct { struct { long value[2]; } integer; } value; };
struct snd_kcontrol { void *chip; };
struct snd_soc_component { void *drvdata; };
#define snd_kcontrol_chip(k) ((k)->chip)
#define snd_soc_component_get_drvdata(c) ((c)->drvdata)
static int reached(void) { assert(!"past the refusal"); return 0; }
#define guard(t) (void)reached(); (void)
#define scoped_guard(t, l) for (int _g = reached(); _g; _g = 0)
#define prot_sleeping() reached()
#define cs35l43_member(a) reached()
#define cs35l43_mode_idle(l) reached()
static struct cs35l43_private *rango_amps[2];
static struct { int setup; bool active, mode_busy, receiver, r_refused; unsigned int puts; } rango_daily;
'''

TESTS = r'''
static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %d ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static int coeff_mark;
static int coeffs_since(void) { int n = coeffs - coeff_mark; coeff_mark = coeffs; return n; }

static struct cs35l43_protection P;
static struct device dev;
static struct cs35l43_private amp = { &codec_map, &P, &dev };

/* A freshly preloaded side; @rested with the DSP at READY after PAUSE. */
static void fresh(bool rested, bool applied)
{
	memset(&P, 0, sizeof(P));
	P.dsp.regmap = &dsp_map;
	P.dsp.booted = P.dsp.running = P.ready = P.initialized = true;
	P.applied = applied;
	P.rested = rested;
	state = 0;
	last = rested ? 2 : 0;
	n_play = n_pause = i_pause = i_play = mbox_writes = 0;
	coeff_mark = coeffs;
	fail_pause_read = -1;
	errs = 0;
	sleep_extra = 0;
}

static void answers(u32 mailbox, u32 active)
{
	play_answer[0] = mailbox;
	play_answer[1] = active;
	n_play = 2;
}

static void pauses(const u32 *s, unsigned int n)
{
	memcpy(pause_answer, s, n * sizeof(*s));
	n_pause = n;
}

int main(void)
{
	int ret;

	/* Cold: WAITING twice, delta applied once, not warm. */
	fresh(false, false);
	answers(1, 1);
	ret = prot_command(&amp, true);
	CHECK(!ret && !P.warm && P.applied && P.playing && !P.rested && coeffs == 2,
	      "cold PLAY %d", ret);
	CHECK(P.trace.result == 0 && P.trace.pre.begin && !P.trace.pre.state && !P.trace.pre.last &&
	      P.trace.mailbox.state == 1 && P.trace.active.state == 1, "cold trace");

	/* Cold answering RUNNING: refused, sticky, the PAUSE does not clear it. */
	fresh(false, true);
	answers(2, 2);
	ret = prot_command(&amp, true);
	CHECK(ret == -EIO && P.error == -EIO && P.trace.result == -EIO, "cold RUNNING %d", ret);
	{
		const u32 s[] = { 6, 0 };

		pauses(s, 2);
	}
	ret = prot_command(&amp, false);
	CHECK(!ret && !P.playing && P.error == -EIO && !P.rested, "clean PAUSE after a refusal %d", ret);
	mbox_writes = 0;
	answers(1, 1);
	ret = prot_command(&amp, true);
	CHECK(ret == -EIO && !mbox_writes && P.trace.result == -EIO && !P.trace.sent,
	      "PLAY after a refusal: no mailbox write %d %u", ret, mbox_writes);

	/* Refused earpiece, speaker cold, refused earpiece, speaker warm. */
	{
		const u32 s[] = { 6, 0 };
		struct snd_soc_component c = { &amp };
		struct snd_kcontrol k = { &c };
		struct snd_ctl_elem_value v = { .value.integer.value = { 1 } };
		struct cs35l43_protection before;

		fresh(false, false);
		for (int warm = 0; warm < 2; warm++) {
			u64 at = now_ns;

			memcpy(&before, &P, sizeof(P));
			ret = cs35l43_earpiece_put(&k, &v);
			CHECK(ret == -EOPNOTSUPP && !memcmp(&before, &P, sizeof(P)) &&
			      at == now_ns && !errs, "refused earpiece %d: %d", warm, ret);
			answers(warm ? 2 : 1, warm ? 2 : 1);
			ret = prot_command(&amp, true);
			CHECK(!ret && P.playing && P.warm == warm && !P.error,
			      "speaker after it, warm=%d: %d", warm, ret);
			pauses(s, 2);
			ret = prot_command(&amp, false);
			CHECK(!ret && !P.playing && !P.error, "its PAUSE %d", ret);
			/* As the paired stop does after a verified shutdown. */
			P.rested = true;
		}
	}

	/* Rested: RUNNING at once, warm; WAITING then RUNNING too. */
	fresh(true, true);
	answers(2, 2);
	ret = prot_command(&amp, true);
	CHECK(!ret && P.warm && !P.rested && P.trace.pre.last == 2, "warm PLAY %d", ret);
	fresh(true, true);
	answers(1, 2);
	ret = prot_command(&amp, true);
	CHECK(!ret && P.warm, "warm WAITING then RUNNING %d", ret);
	fresh(true, true);
	answers(1, 1);
	ret = prot_command(&amp, true);
	CHECK(!ret && P.warm, "warm WAITING twice %d", ret);
	/* Never back from RUNNING to WAITING. */
	fresh(true, true);
	answers(2, 1);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && P.error == -EPROTO, "RUNNING back to WAITING %d", ret);
	/* RAMPDOWN, AUX, READY or junk after PLAY: never. */
	{
		const u32 bad[] = { 0, 6, 7, 3, 8, 0xff };

		for (unsigned int i = 0; i < ARRAY_SIZE(bad); i++) {
			fresh(true, true);
			answers(bad[i], bad[i]);
			ret = prot_command(&amp, true);
			CHECK(ret && P.error, "warm PLAY state %u: %d", bad[i], ret);
			fresh(false, true);
			answers(bad[i], bad[i]);
			ret = prot_command(&amp, true);
			CHECK(ret && P.error, "cold PLAY state %u: %d", bad[i], ret);
		}
	}
	/* LAST_CMD not PLAY after PLAY: refused. */
	fresh(true, true);
	answers(2, 2);
	n_play = 0;
	state = 2;
	ret = prot_command(&amp, true);
	CHECK(ret, "stale answer %d", ret);

	/* Rested without the delta applied: an invariant break, refused before the mailbox. */
	fresh(true, false);
	answers(2, 2);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && !mbox_writes && !coeffs_since(), "rested without delta %d", ret);

	/* pre must match rested exactly. */
	fresh(true, true);
	last = 0;
	answers(2, 2);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && !mbox_writes, "rested with LAST 0 %d", ret);
	fresh(false, true);
	last = 2;
	answers(1, 1);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && !mbox_writes, "not rested with LAST PAUSE %d", ret);
	fresh(true, true);
	state = 6;
	answers(2, 2);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && !mbox_writes, "rested, pre RAMPDOWN %d", ret);

	/* The trace is fresh per PLAY: no reads of the previous one survive. */
	fresh(true, true);
	answers(2, 2);
	prot_command(&amp, true);
	P.playing = false;
	P.rested = false;
	state = 0;
	last = 2;
	answers(1, 1);
	ret = prot_command(&amp, true);
	CHECK(ret == -EPROTO && !P.trace.mailbox.begin && !P.trace.active.begin && !P.trace.sent &&
	      P.trace.result == -EPROTO, "trace fresh per PLAY %d", ret);

	/* PAUSE: RAMPDOWN polled to READY in time. */
	{
		const u32 ok[] = { 6, 6, 6, 0 }, stuck[] = { 6 }, back[] = { 0, 6 }, run[] = { 2 };

		fresh(false, true);
		P.playing = true;
		pauses(ok, 4);
		ret = prot_command(&amp, false);
		CHECK(!ret && !P.playing && P.pause_count == 4, "PAUSE 6,6,6,0: %d %u", ret, P.pause_count);
		fresh(false, true);
		P.playing = true;
		pauses(stuck, 1);
		ret = prot_command(&amp, false);
		CHECK(ret == -ETIMEDOUT && P.playing && P.error == -ETIMEDOUT && P.pause_count >= 1,
		      "PAUSE stuck in RAMPDOWN %d", ret);
		fresh(false, true);
		P.playing = true;
		pauses(back, 2);
		ret = prot_command(&amp, false);
		CHECK(!ret && P.pause_count == 1, "READY ends the poll %d", ret);
		fresh(false, true);
		P.playing = true;
		pauses(run, 1);
		ret = prot_command(&amp, false);
		CHECK(ret == -EIO && P.playing && P.error, "PAUSE answered RUNNING %d", ret);
		fresh(false, true);
		P.playing = true;
		pauses(ok, 4);
		fail_pause_read = 1;
		ret = prot_command(&amp, false);
		CHECK(ret == -EIO && P.pause_count == 2 && P.pause_reads[1].rc == -EIO,
		      "PAUSE read error kept %d", ret);
	}
	/* The 5 ms bound, the read's end included: 4999999 ns in time, 5000000 late. */
	for (int late = 0; late < 2; late++) {
		const u32 once[] = { 0 };
		u64 sent;

		fresh(false, true);
		P.playing = true;
		pauses(once, 1);
		/* sent stamp at s; the read ends at s + 2 ms + calls; place it at the bound. */
		now_ns = 10000000;
		sleep_extra = late ? 2997000 : 2996999;
		ret = prot_command(&amp, false);
		sent = P.pause_sent;
		CHECK(late ? ret == -ETIMEDOUT : !ret, "read end at sent+%llu: %d",
		      (unsigned long long)(P.pause_reads[0].at - sent), ret);
		CHECK(P.pause_reads[0].at - sent == (late ? 5000000 : 4999999), "bound placed %llu",
		      (unsigned long long)(P.pause_reads[0].at - sent));
	}
	if (fails)
		return 1;
	printf("WARM_TEST=PASS\n");
	return 0;
}
'''
parts.append(EARPIECE)
parts.append(fn(codec, 'static int cs35l43_earpiece_put(struct snd_kcontrol *kcontrol,'))
extra=r"""
#undef scoped_guard
#define scoped_guard(t,l) if (1)
struct cs35l43_trial { bool armed; };
#define CS35L43_IRQ1_EINT_1 0
#define CS35L43_MSM_PDN_DONE_EINT1_MASK 1
#define regmap_write_bits(...) abort()
#define cs35l43_patch(...) (abort(),0)
#define cs35l43_end_watch() 0
#define cs35l43_cutoff_stopping(...) ((void)0)
#define cs35l43_cutoff_trip(...) abort()
#define cs35l43_daily_halt(p) (rango_daily.halted = true)
#define cs35l43_daily_stop(a,e) (e)
#undef guard
#undef prot_sleeping
#define guard(t) (void)
#define GENMASK(a,b) 0
#define CS35L43_IRQ1_EINT_3 4
#define atomic_read(x) irq
#define prot_sleeping() sleeping
#define cs35l43_cutoff_armed() armed
#define cs35l43_cutoff_latched() latched
static int irq, sleeping, armed, latched, rango_irq_lock;
static struct { int lock; u64 bound, epoch; int error; } rango_ep1;
#define cs35l43_stop_requested() false
#define cs35l43_ep1_unbind() ((void)0)
#define cs35l43_report_flush(...) ((void)0)
static int verified;
static int cs35l43_verify_off(struct regmap *m) {verified++;return 0;}
"""
parts.insert(0,'#include <stdlib.h>\n')
parts=[s.replace('struct device *dev;', 'struct device *dev; bool amp_powered; u64 clock_epoch;').replace('bool active, mode_busy','u64 gen; unsigned played; bool was_warm, cancelled, ended, starting, halted, rx, active, mode_busy') for s in parts]
parts.append(extra)
parts.append(fn(codec,'static int cs35l43_pair_off(struct cs35l43_private *amp, int fault)\n{'))
for f in ('cs35l43_pair_history', 'cs35l43_abort_side', 'cs35l43_abort_finish'):
    parts.append(fn(codec,'static int '+f+'('))
parts.append(fn(codec,'static int cs35l43_start_failed('))
# Keep the fixture's original global mailbox for L and the stock tests.
# Only the fake regmap I/O needs to distinguish R's second mailbox.
import re
io_start=parts[1].index("static int regmap_write(")
io_end=parts[1].index("struct device {")
io=parts[1][io_start:io_end]
registers="state last i_play i_pause".split()
right='static struct regmap rmap={2};\nstatic u32 r_state,r_last,r_i_play,r_i_pause;\n'
for key in registers:
    io=re.sub(r'\b'+key+r'\b',f'(*(m==&rmap ? &r_{key} : &{key}))',io)
parts[1]=parts[1][:io_start]+right+io+parts[1][io_end:]
body=r"""
 for (int warm=0;warm<=1;warm++) {
  for (int point=0;point<=3;point++) {
   struct cs35l43_trial t={0};
   const u32 pa[]={6,0};
   int played=point<2 ? point : 2;
   fresh(warm,warm);
   struct cs35l43_protection other=P;
   struct cs35l43_private r={&codec_map,&other,&dev};
   other.dsp.regmap=&rmap;
   r_state=state; r_last=last; r_i_play=r_i_pause=0;
   rango_amps[0]=&amp; rango_amps[1]=&r;
   rango_daily.halted=false;
   rango_daily.cancelled=false;
   rango_daily.played=0;
   rango_daily.gen=rango_generation.v;
   amp.clock_epoch=r.clock_epoch=rango_ep1.epoch=rango_ep1.bound=3;
   assert(!cs35l43_pair_history());
   rango_daily.active=true;
   answers(warm?2:1,warm?2:1);
   for (int i=0;i<played;i++) {
      struct cs35l43_protection *p=rango_amps[i]->protection;
      assert(!prot_command(rango_amps[i],true));
      rango_daily.played |= BIT(i); assert(p->playing && !p->rested && p->applied);
   }
   if (point==3) {
      for (int i=0;i<2;i++) {
         struct prot_window w={0};
         assert(!prot_window_read(rango_amps[i]->protection,&w));
         assert(w.state==(warm?2:1) && w.last==1);
      }
   }
   rango_daily.halted=true;
   pauses(pa,2);
   verified=0;
   rango_daily.cancelled=true;
   assert(!cs35l43_start_failed(&amp,&t,-ECANCELED));
   assert(!rango_daily.active && !P.playing && !other.playing);
   assert(!P.error && !other.error && verified==4);
   assert(mbox_writes==2u*played);
   bool split=played==1 && !warm;
   if (played && !split) {
     assert(P.rested && other.rested);
     P.rested=false;
     other.rested=played==1;
     rango_ep1.bound=3;
#define NEG(x,bad) do { __typeof__(x) old=(x); x=(bad); assert(cs35l43_abort_finish()<0); assert(!P.rested); x=old; } while(0)
     NEG(rango_ep1.epoch,4); NEG(rango_ep1.bound,0); NEG(rango_ep1.error,-EIO);
     NEG(irq,-EIO); NEG(sleeping,1); NEG(latched,1); NEG(armed,1);
     NEG(rango_generation.v,17); NEG(r.clock_epoch,4); NEG(P.pause_count,0);
     NEG(P.pause_reads[P.pause_count-1].at,P.pause_sent+PROT_PAUSE_NS);
     NEG(P.trace.result,-EIO); NEG(P.playing,true); NEG(P.pause_attempted,false);
     NEG(P.applied,false); NEG(other.applied,false); NEG(other.error,-EIO);
     NEG(other.epoch,17); NEG(other.pup_pending,true); NEG(other.off_error,-EIO);
     NEG(amp.amp_powered,true); NEG(r_state,6); NEG(r_last,0);
     assert(!cs35l43_abort_finish());
     assert(P.rested && other.rested);
   }
   P.play_attempted=other.play_attempted=false;
   P.pause_attempted=other.pause_attempted=false;
   rango_daily.halted=false;
   if (split) {
     assert(cs35l43_pair_history()==-EPROTO);
   } else {
     u32 saved=r_last;
     r_last=7;
     assert(cs35l43_pair_history()==-EPROTO);
     r_last=saved;
     assert(!cs35l43_pair_history());
     answers(warm||played?2:1,warm||played?2:1);
     assert(!prot_command(&amp,true));
     assert(!prot_command(&r,true));
   }
   assert(mbox_writes==2u*played+(split?0:2));
   rango_amps[0]=rango_amps[1]=NULL;
   coeffs=coeff_mark=0;
  }
 }
 for (int armed_now=0;armed_now<=1;armed_now++) {
    fresh(false,false);
    struct cs35l43_trial t={.armed=armed_now};
    rango_amps[0]=&amp;
    rango_daily.played=0;
    rango_daily.halted=true;
    rango_daily.cancelled=false;
    assert(cs35l43_start_failed(&amp,&t,-ECANCELED)==-ECANCELED);
    assert(!mbox_writes);
 }
 rango_daily.halted=false;
 rango_amps[0]=rango_amps[1]=NULL;
 coeffs=coeff_mark=0;
 assert(!warm_tests());
 printf("RECOVERY=PASS\n");
 return 0;
"""
parts.append(TESTS.replace('int main(void)', 'static int warm_tests(void)'))
parts.append('int main(void)\n{\n'+body+'}\n')
src = ''.join(parts)
with tempfile.TemporaryDirectory() as tmp:
    c = Path(tmp) / 'warm.c'
    c.write_text(src)
    for cc in ('gcc', 'clang'):
        exe = Path(tmp) / f'warm-{cc}'
        subprocess.run([cc, '-std=gnu11', '-g', '-O1', '-Wall', '-Werror', '-Wno-unused-function',
                        '-Wno-unused-but-set-variable',
                        '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                        '-o', str(exe), str(c)], check=True)
        r = subprocess.run([str(exe)], capture_output=True, text=True, env=dict(os.environ))
        sys.stdout.write(f'{cc} {r.stdout}')
        if r.returncode:
            sys.exit(r.stderr or 'FAIL')
print('RECOVERY=PASS')
