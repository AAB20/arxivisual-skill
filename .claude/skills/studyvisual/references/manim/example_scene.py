"""Reference scene for arxiv-manim-generator. Works unchanged for ar / tr / en:
only the strings differ. This copy uses Arabic on-screen text and narration."""
from manim import *
from manim_voiceover import VoiceoverScene
from axv_runtime import *


class Scene1(VoiceoverScene):
    def construct(self):
        setup_voice(self)

        # Beat 1: title
        title = title_text("الانتباه بالضرب النقطي")
        subtitle = ltext("كيف يقرّر كل رمز إلى أين ينظر؟", size=30, color=GRAY_B)
        subtitle.next_to(title, DOWN, buff=0.4)
        with self.voiceover(text="في نموذج المحوّل، تقرّر كل كلمة أي الكلمات الأخرى تستحق انتباهها، وهذه الآلية هي قلب النموذج.") as tracker:
            self.play(Write(title), FadeIn(subtitle, shift=UP * 0.3), run_time=tracker.duration)
        self.play(FadeOut(title), FadeOut(subtitle))

        # Beat 2: queries, keys, values as three boxes in reading order
        def block(label_math, caption, color):
            box = RoundedRectangle(width=2.2, height=1.4, corner_radius=0.15, color=color)
            sym = MathTex(label_math, font_size=56, color=color).move_to(box)
            cap = ltext(caption, size=26, color=color).next_to(box, DOWN, buff=0.3)
            return VGroup(box, sym, cap)

        q = block("Q", "الاستعلامات", BLUE_C)
        k = block("K", "المفاتيح", YELLOW_C)
        v = block("V", "القيم", GREEN_C)
        qkv = row(q, k, v, buff=1.0).move_to(UP * 0.5)
        with self.voiceover(text="كل كلمة تُنتج ثلاثة متجهات: استعلامًا يعبّر عمّا تبحث عنه، ومفتاحًا يصف محتواها، وقيمةً تحمل المعلومة نفسها.") as tracker:
            self.play(LaggedStart(*[FadeIn(b, shift=UP * 0.3) for b in qkv], lag_ratio=0.4), run_time=tracker.duration)

        # Beat 3: the formula, built from Q and K
        eq = MathTex(r"\mathrm{softmax}", r"\left(\frac{QK^T}{\sqrt{d_k}}\right)", r"V", font_size=60)
        eq.move_to(DOWN * 2.3)
        eq[1].set_color(YELLOW_C)
        eq[2].set_color(GREEN_C)
        with self.voiceover(text="نقارن استعلام كل كلمة بجميع المفاتيح بالضرب النقطي، ثم نقسم على جذر البُعد حتى تبقى القيم مستقرة.") as tracker:
            self.play(Write(eq[1]), Indicate(q[0]), Indicate(k[0]), run_time=tracker.duration)

        # Beat 4: softmax turns scores into weights, weights mix the values
        with self.voiceover(text="تحوّل دالة سوفت ماكس الدرجات إلى أوزان مجموعها واحد، ثم نجمع القيم بهذه الأوزان لنحصل على تمثيل جديد.") as tracker:
            self.play(Write(eq[0]), Write(eq[2]), Circumscribe(v, color=GREEN_C), run_time=tracker.duration)

        # Beat 5: takeaway
        self.play(FadeOut(qkv), eq.animate.move_to(ORIGIN).scale(1.1))
        takeaway = ltext("كل كلمة ترى الجملة كاملة في خطوة واحدة", size=32, color=TEAL_C)
        takeaway.next_to(eq, DOWN, buff=0.6)
        with self.voiceover(text="بهذه الطريقة ترى كل كلمة الجملة كلها دفعة واحدة، دون الحاجة إلى المرور عليها كلمةً بعد كلمة.") as tracker:
            self.play(FadeIn(takeaway, shift=UP * 0.2), run_time=tracker.duration)
        self.wait(0.5)
