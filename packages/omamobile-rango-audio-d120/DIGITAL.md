# Isolated digital zero pair

Only for an offline review of the d120 diagnostic. Both module and user
packages are required at release 18. Use the Linux commit in build-zero,
an existing d120 build tree (including its source link), LLVM r596125
and an empty destination per invocation.

    ./build-zero "$LINUX" "$BUILD" "$FRESH"

Copy the resulting three .ko files to the PKGBUILD directory. The recipe
pins all three. No generated module or firmware belongs in source control.
The card imports only the digital clock interlock. GLOBAL and AMP stay
clear, including while both DSPs receive PLAY. The installed service
stops after verifying the held state. No continuation is installed.
Only the separately reviewed controller can request the proposed
one-shot test. No speaker or protection efficacy claim follows.

Three uncached reads of XM 416 through 418 use one 12-byte SPI
transaction each. The two samples in the PLAY path keep the original
state gates and the PAUSE path is unchanged. Read AUDIO_EN_STATUS
separately before PLAY and before applying the profile. No global
power, amplifier enable or additional PLL force is requested.

Verify live reference, frame monitor, TDM0 clock roles, RX geometry and
the side-specific ASPRX1 slot on both codecs before the first PLAY.
Keep the SPI ceiling at 4 MHz after preload. One live STS2 sample between
the enable observation and delta provides timing evidence. On a read
error abort immediately. Neither sample proves uninterrupted clock lock.

Only a clean initial queue, full TX and exact ten-byte EP1 off echo
can set echo_1_0. Record the comparison result alongside header metadata.
This observation does not establish physical source shutdown. A setup
failure remains terminal even when both outputs are verified off.
Do not retry or continue after a failed observation.
