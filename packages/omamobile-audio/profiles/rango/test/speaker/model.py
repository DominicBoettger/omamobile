# SPDX-License-Identifier: MIT
import subprocess as sp
import sys
import os
import numpy as np

scale = 6129 / 3072


def render(x, db=6, n=257):
    raw = sp.check_output([sys.argv[1], str(db), str(n)], input=x.astype('<f4').tobytes())
    return np.frombuffer(raw, '<f4').reshape(x.shape)*32768


def check(y):
    assert np.isfinite(y).all() and np.max(np.abs(y)) <= 6129
    assert np.abs(np.rint(y)).max() <= 6129
    for side in y.T:
        e = np.r_[0., np.cumsum(np.rint(side).astype(float)**2)]
        for n, cap in ((960, 1376), (48000, 1036), (1440000, 896)):
            assert np.max(e[n:]-e[:-n]) < (cap*scale + .501)**2*n


# Low enough to keep the shared gain fixed. Fold attenuation at the bell centre.
tone = .01*np.sin(2*np.pi*3082*np.arange(48000)/48000)
pair = np.column_stack((tone, tone)).astype("<f4")
fold = np.frombuffer(sp.check_output([sys.argv[1]], input=pair.tobytes(),
                                     env=dict(os.environ, FOLDED="1")), "<f4").reshape(-1, 2)
rms = np.sqrt(np.mean(fold[-24000:].astype(float)**2, axis=0))
assert abs(20*np.log10(rms[0]/rms[1])+7.3) < .01
assert np.array_equal(fold[:,1]*32768, render(pair)[:,1])

rng = np.random.default_rng(42)
x = rng.choice([-1., 1.], size=(48000*64, 2))
x[::6137] = np.inf, np.nan
x[48000:48000*35] = np.sin(np.arange(48000*34)[:, None]*.3)*[1, -.5]
x[48000*35:48000*37] = 0
for db in (3, 6):
    y = render(x, db)
    check(y)
    assert np.array_equal(y[:100000], render(x[:100000], db, 1))
    assert np.array_equal(y, render(x, db, 1024))
    z = y[52000:48000*34]
    assert np.max(abs(z[:, 0]+2*z[:, 1])) < .001

    # Independent Butterworth + FIR impulse at a level below the knee.
    w = 2*np.pi*900/48000
    t = np.exp(-2j*np.pi*np.fft.rfftfreq(8192))
    h = ((1+t)/2)**2
    for q in (.5411961, 1.30656296):
        a = np.sin(w)/(2*q)
        h *= (1+np.cos(w))/2*(1-t)**2 / ((1+a)-2*np.cos(w)*t+(1-a)*t*t)
    quiet = np.zeros((8192, 2))
    quiet[0, 0] = .125
    out = render(quiet, db)
    assert not out[:2304].any() and not out[:, 1].any()
    assert np.max(abs(out[2304:, 0]-np.fft.irfft(h)[:-2304]*.125*2537*scale*10**(db/20))) < .002
print('MAKEUP_MODEL=PASS')
