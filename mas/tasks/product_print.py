"""Printable exercises. All labels come from trusted catalogue definitions."""


def pages(spec, canvas, text, box, table, x, width):
    style = spec["design"]
    ink, accent, tint = style["ink"], style["accent"], style["input"]
    key = spec["key"]
    for index, title in enumerate(spec["pages"], 1):
        text(x, 46, "TOM PLAZA    /    " + spec["family"], 11, accent, True)
        text(x+width-45, 46, f"0{index} / 03", 10, ink, True)
        box(x, 60, width, 2, accent)
        text(x, 110, title, style["heading"], ink, True)
        if index == 1:
            text(x, 147, spec["audience"] + "    /    " + style["theme"], 12, accent)
            for i, tip in enumerate(spec["guide"]):
                y = 195+i*110
                box(x, y, width, 90, tint)
                text(x+14, y+30, f"0{i+1}   /   " + ("Hazırla", "Uygula", "Kontrol et")[i], 12, accent, True)
                text(x+14, y+61, tip, 10, limit=width-28)
            text(x, 580, "Hesaplama", 15, ink, True)
            text(x, 613, spec["rules"], 11)
            text(x, 710, "İkinci sayfayı ihtiyaç duydukça çoğalt. Son sayfayı değerlendirme için kullan.", 10)
        elif index == 2 and key == "aliskanlik":
            text(x, 143, "Alışkanlık   __________________________       Ay / yıl   ______________")
            table(164, ("Gün", "1", "2", "3", "4", "5", "6", "7", "Oran"),
                  (.18, *([.09]*7), .19), ["1–7", "8–14", "15–21", "22–28", "29–31"], 55)
            text(x, 530, "Her satırda ilk günden başla. Ayın dışındaki kutuları çizerek kapat.")
            text(x, 590, "Tamamlanan gün   _______     Ayın gün sayısı   _______     Aylık oran   _______")
        elif index == 2 and key == "sinav":
            text(x, 145, "Sınav   __________________________     Tarih   __________________")
            table(178, ("Ders", "Konu", "Tarih", "Durum", "Tekrar tarihi"),
                  (.18,.25,.18,.18,.21), [""]*13, 40)
        elif index == 2:
            text(x, 145, "Hedefim   _________________________     Hedef tutar (TL)   _____________")
            table(178, ("Ay", "Birikim (TL)", "Katkı (TL)", "Kalan (TL)", "İlerleme"),
                  (.14,.24,.22,.22,.18), [str(i) for i in range(1,13)], 42)
        else:
            labels = {"sinav": ("Konu sayısı", "Tamamlanan", "İlerleme yüzdesi"),
                      "aliskanlik": ("Geçerli gün", "Tamamlanan gün", "Aylık oran"),
                      "tasarruf": ("Kalan tutar", "Aylık katkı", "Tahmini ay sayısı")}
            table(145, ("Ölçüt", "Sonuç"), (.55,.45), labels[key], 43)
            for i, title in enumerate(("Hangi adım işe yaradı?", "Beni ne zorladı?", "Bir sonraki hedefim")):
                y = 367+i*133
                text(x, y, title, 13, accent, True)
                for j in range(3):
                    box(x, y+30+j*28, width, .7, "A5BBC1")
        box(x, 767, width, 1, accent)
        text(x, 794, spec["type"] + "    /    " + spec["id"][:12], 9, accent)
        canvas.showPage()
