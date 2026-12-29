# D03-FINAL · host only

Use a clean Task D checkout with Linux, GCC C++17, OpenSSL development files, Bash, Python 3.10+, NumPy and Matplotlib. Provide the local W1 original archive in a private directory. The script reads it in memory, checks SHA256, the archive manifest, CRC and the original byte stream. Never commit the input or the output folder.

    git archive 39f397552dc2ee8505c604b347ddf0caae354b24 tools/act06/interface | tar -x -C "$DEPS"
    git archive 5bbca48b8aedc99148f4769d99d26d19121e25f1 firmware/petfeeder/components/behavior_core | tar -x -C "$DEPS"
    bash tools/feeding/final/reproduce.sh "$DEPS/tools/act06/interface" "$DEPS/firmware/petfeeder/components/behavior_core" "$FIELD" "$NEW_OUTPUT"

The first two commands assume the local integration refs are available and DEPS exists outside the project. The second input can also use the frozen VIS04 behavior sources. For synthetic-only checks without W1 use the D03-A instructions. Tests rely on assertions. Keep Python optimization disabled.

The real controllers run with the ACT06 simulation port. Archived weights are observations. Trial endpoint injection, presence signals and commanded movements are synthetic. The threshold contracts are independent. Rule A requires less than 5 g. Feeding accepts up to and including 5 g subject to all other guards. A fresh but out-of-order nonzero exit epoch can release the original controller visit latch. Enforce ordered events per boot at ingress before enabling automation.

The host file snapshot covers quota and transaction records with an outer digest. A separate negative control deliberately strips both the digest and business history, corrupts one recent ID and reproduces reacceptance. This does not validate NVS persistence. No physical backend is available in this harness.
