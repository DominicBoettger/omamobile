# Isolated digital zero pair

Only for an offline review of the d120 diagnostic. Both module and user
packages are required at release 16. Use the Linux commit in build-zero,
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
