// SPDX-License-Identifier: MIT
// Fold, media, L only. RBJ bell at 3082 Hz, Q 0.63, -7.3 dB at 48 kHz.
// Normalised numerator b0..2, denominator 1,a1,a2. No gain on R.
static const double fold_eq[5] = {.8171122401, -1.2476663631, .5394615605, -1.2476663631,
                                  .3565738005};
