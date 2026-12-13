# Isolated digital zero pair

Only for an offline review of the d120 diagnostic. Both module and user
packages are required at release 17. Use the Linux commit in build-zero,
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

Record only the command header metadata for source stop. A matching
reply confirms a control transaction. Hardware source state remains
unproven. Unbind and idle errors are returned to the caller.
