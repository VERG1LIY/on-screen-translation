package io.github.verg1liy.onscreentranslation;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Standalone JVM checks (run this class's main); no Android, network, or test libraries needed. */
public final class SpeechFragmenterChecks {
    static final int FRAME = SpeechFragmenter.RATE / 25;
    static final class Feed {
        final List<short[]> out = new ArrayList<>();
        final SpeechFragmenter f;
        final short[] reused = new short[FRAME];
        Feed(boolean live, SpeechFragmenter.Preset p) { f = new SpeechFragmenter(live, p, out::add); }
        void frames(int n, int value) {
            Arrays.fill(reused, (short)value);
            for (int i = 0; i < n; i++) f.accept(reused, FRAME, value == 0 ? 0.0 : .1);
        }
    }
    static void expect(boolean ok, String label) { if (!ok) throw new AssertionError(label); }
    static void target(SpeechFragmenter.Preset preset, int frames) {
        Feed f = new Feed(true, preset);
        f.frames(frames, 123); expect(f.out.isEmpty(), "never cut voiced at soft target");
        f.frames(1,0); expect(f.out.isEmpty(), "one 40 ms dip is too short");
        f.frames(1,0); expect(f.out.size() == 1, "80 ms boundary after target");
        expect(f.out.get(0).length == FRAME*(frames+2), "passed exact PCM");
        expect(f.out.get(0)[0] == 123, "safe with reused capture buffer");
    }
    static void unchanged(boolean lan, SpeechFragmenter.Preset p) {
        Feed f = new Feed(lan,p);
        int limit = lan ? 70 : 150;
        f.frames(limit-1,12); expect(f.out.isEmpty(), "legacy hard bound no earlier");
        f.frames(1,12); expect(f.out.size()==1 && f.out.get(0).length==FRAME*limit, "legacy hard bound");
        f.frames(68,12); f.frames(1,0); expect(f.out.size()==1, "legacy ignores 40 ms gap");
        f.frames(lan?1:11,0); expect(f.out.size()==1+(lan?1:0), "legacy hard or quiet thresholds");
        if (!lan) { f.frames(1,0); expect(f.out.size()==2, "external API pause 500 ms"); }
    }
    public static void main(String[] args) {
        expect(SpeechFragmenter.Preset.restore("bogus")==SpeechFragmenter.Preset.ORIGINAL, "fallback");
        target(SpeechFragmenter.Preset.BALANCED,50);
        target(SpeechFragmenter.Preset.FAST,38);
        Feed f = new Feed(true, SpeechFragmenter.Preset.FAST);
        f.frames(10,0); f.frames(1,11); f.frames(10,0); expect(f.out.isEmpty(), "ignore isolated click");
        f.frames(5,11); f.frames(5,0);
        expect(f.out.size()==1 && f.out.get(0)[0]==0, "pre-roll retained on genuine speech");
        expect(f.out.get(0).length==SpeechFragmenter.RATE*(150+200+125)/1000, "lead and trimmed tail");
        Feed c = new Feed(true, SpeechFragmenter.Preset.FAST);
        c.frames(49,12); expect(c.out.isEmpty(), "continuous speech can exceed fast target");
        c.frames(1,12); expect(c.out.size()==1,"hard fallback for continuous speech");
        c.frames(1,13); c.frames(5,0);
        expect(c.out.size()==2 && c.out.get(1)[0]==13, "keep syllable after forced split");
        int voiced=0;
        for(short[] part:c.out) for(short sample:part) if(sample!=0) voiced++;
        expect(voiced==FRAME*51,"no overlap or lost voice samples");
        unchanged(true, SpeechFragmenter.Preset.ORIGINAL);
        for(SpeechFragmenter.Preset p:SpeechFragmenter.Preset.values()) unchanged(false,p);
        System.out.println("SpeechFragmenterChecks: PASS");
    }
}
