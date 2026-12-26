package io.github.verg1liy.onscreentranslation;

import java.util.Arrays;

/** Playback PCM segmenter; synchronous on the capture thread. Android-free for regression tests. */
final class SpeechFragmenter {
    static final int RATE = 48000;
    private static int ms(int value) { return RATE * value / 1000; }

    enum Preset {
        BALANCED(2000, 2800), FAST(1500, 2000), ORIGINAL(2800, 2800);
        final int targetMs, hardMs;
        Preset(int target, int hard) { targetMs = target; hardMs = hard; }
        static Preset restore(String name) {
            for (Preset p : values()) if (p.name().equals(name)) return p;
            return ORIGINAL;
        }
    }

    interface Sink { void send(short[] pcm); }

    private final Sink sink;
    private final boolean lan, adaptive;
    private final int target, hard, pause, minimumVoiced;
    private final short[] preRoll = new short[ms(150)], buffer;
    private int preRollSize, size, voiced, silence;
    private boolean mayContinue, continuation;

    SpeechFragmenter(boolean lan, Preset preset, Sink sink) {
        this.lan = lan;
        this.sink = sink;
        adaptive = lan && preset != Preset.ORIGINAL;
        target = ms(lan ? preset.targetMs : 6000);
        hard = ms(lan ? preset.hardMs : 6000);
        pause = ms(lan ? 180 : 500);
        minimumVoiced = ms(lan ? 160 : 250);
        // AudioRecord uses at most 40 ms per read. Keep frame-granularity timing
        // and accept an exact final read shorter than a full frame.
        buffer = new short[hard + ms(40)];
    }

    void accept(short[] samples, int count, double level) {
        if (count < 0 || count > samples.length) throw new IllegalArgumentException("Invalid PCM count");
        final boolean audible = level >= 0.003;
        // Splitting oversized reads bounds the copy without dropping PCM.
        for (int start = 0; start < count; start += ms(40)) {
            frame(samples, start, Math.min(ms(40), count - start), audible);
        }
    }

    private void frame(short[] samples, int start, int count, boolean audible) {
        if (size == 0) {
            if (!audible) {
                mayContinue = false;
                int copied = Math.min(count, preRoll.length);
                int kept = Math.min(preRollSize, preRoll.length - copied);
                System.arraycopy(preRoll, preRollSize - kept, preRoll, 0, kept);
                System.arraycopy(samples, start + count - copied, preRoll, kept, copied);
                preRollSize = kept + copied;
                return;
            }
            continuation = mayContinue;
            mayContinue = false;
            System.arraycopy(preRoll, 0, buffer, 0, preRollSize);
            size = preRollSize;
        }
        System.arraycopy(samples, start, buffer, size, count);
        size += count;
        if (audible) { voiced += count; silence = 0; }
        else { silence += count; }

        // Target is not a deadline: wait for a dip instead of chopping at 1.5/2 s
        // mid-word. Only uninterrupted speech reaches the hard fallback.
        boolean softBoundary = adaptive && size >= target && silence >= ms(80);
        if (!softBoundary && silence < pause && size < hard) return;
        // A short remaining syllable immediately after a forced split is speech,
        // not an isolated noise burst. Preserve it only in the new LAN profiles.
        if (voiced >= minimumVoiced || (adaptive && continuation && voiced > 0)) {
            int trim = lan ? Math.max(0, silence - ms(125)) : 0;
            sink.send(Arrays.copyOf(buffer, size - trim));
        }
        mayContinue = adaptive && size >= hard && audible;
        preRollSize = size = voiced = silence = 0;
        continuation = false;
    }
}
