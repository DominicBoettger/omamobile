# Rango silent PM diagnostic

Pair 0.1.2-13 with d120 0.1.4-13. Install both together and reboot.
On the host, extract the six speaker files from the stock CP4A vendor image with
`tools/extract-vendor-firmware -d rango -p -o NEW_STAGE vendor.img`. From
`NEW_STAGE/usr/lib/firmware/updates/cirrus/rango` verify the files against
`NEW_STAGE/rango-speakers.sha256` using an absolute manifest path.
Only those six files go into the corresponding firmware directory. No package
owns them. Neither the files nor the device calibration can be redistributed.

On each boot the service mounts persist read-only with norecovery in a private
mount namespace. It transfers the local calibration to noswap tmpfs for probe
and removes it before reporting AUDIO_BOOT=HELD. Any detected failure
reports AUDIO_BOOT=STOP. A killed or missing service without a final
verdict requires HOLD. There is no AoC start or continuation path.

Codec 954b3ea26 compares 20360 raw packed PM bytes per codec after
MEM_RDY and before starting that core. The only new start condition versus
v12 is CCM cache 0x80 and live 0 at lock. The HALO start operations use
the same cached CCM as ROM stop. Inspect both requested words, the
completion count and the live CCM after enable on each codec. MPU remains masked. EINT1 bit
31 alone is acknowledged. All three banks are masked again at hold.
No IRQ action, component, card or PCM is registered. Limits stay at 6/817.

Require both pm-compare records with match=1 first=-1 rc=0 and inspect
the start and REF samples for faults. OBSERVED and HELD only describe
execution. Always stop, including on clean traces. Return to 0.1.1-1
and d120 0.1.3-2 together with a normal reboot.
