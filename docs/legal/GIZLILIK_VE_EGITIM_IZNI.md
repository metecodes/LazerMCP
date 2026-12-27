# LazerMCP: Gizlilik Metni ve Eğitim İçin Açık Rıza

> **TASLAK. Yayınlanmadı. Hukukçu incelemesi gerekir.**
> Köşeli parantezli yerler doldurulmadan ve 4. bölümdeki notlar kapatılmadan yayınlanmamalı.
> Metin sürümü: `2026-12-25-taslak`

İki metin birbirinden ayrı gösterilir. Aydınlatma metni bilgi verir, onay istemez.
Açık rıza ayrı bir kutudur, işaretsiz gelir ve hizmeti kullanmanın şartı değildir.

---

## 1. Aydınlatma metni

**Veri sorumlusu:** [ad / unvan], [adres], [iletişim adresi]

**Hangi verileri işliyoruz**

| Veri | Neden | Ne kadar süre |
| --- | --- | --- |
| Ad, e-posta, hesap durumu, son giriş | Hesap açmak ve erişim vermek | Hesap silinene kadar [süre] |
| Çizim istekleri, ölçüler, parça tarifleri, kazınacak yazılar | Çizimi üretmek, proje geçmişini göstermek | Projenin son değişikliğinden sonra 30 gün |
| Kayıtlı projenizin SVG/DXF dosyaları | İndirmenizi ve proje geçmişini göstermek | Proje kaydıyla aynı süre; proje silinince dosyaları da silinir |
| Geçici SVG/DXF dosyaları (giriş yapılmadan ya da projeye kaydedilmeden üretilenler) | İndirmenizi sağlamak | 24 saat |
| Yüklediğiniz referans görseller | Çizimi görsele göre hazırlamak | Kısa süreli [süre] |
| IP adresi, kullanım sayısı, kesim geri bildirimi | Güvenlik, kota, hata düzeltme | [süre] |

**Hukuki sebep:** Sözleşmenin kurulması ve ifası, meşru menfaat [hukukçu her satır için belirlesin].
Model eğitimi bu sebeplere dayanmaz. Yalnızca 2. bölümdeki açık rızaya dayanır.

**Kimlere aktarılır:** Barındırma ve veritabanı (Vercel, Supabase). Stüdyo'nun yapay zekâ
özelliğini kullanırsanız isteğiniz, seçilen modele göre OpenAI veya Anthropic'e gönderilir.
Eğitime izin verdiyseniz ayıklanmış örnekler Kaggle'da işlenebilir. Bu şirketlerin sunucuları
yurt dışında olabilir. [Yurt dışına aktarımın hukuki dayanağı]

**Haklarınız:** KVKK madde 11 uyarınca verinizin işlenip işlenmediğini öğrenebilir, bilgi,
düzeltme veya silme isteyebilir, aktarıldığı kişileri öğrenebilir, otomatik analiz sonucuna
itiraz edebilir ve zararınızın giderilmesini isteyebilirsiniz. Başvuru: [iletişim adresi]

---

## 2. Açık rıza: çizimlerin yapay zekâ eğitiminde kullanılması

**Kutunun yanındaki kısa metin (kutu işaretsiz gelir):**

> ☐ Çizim isteklerimin ve oluşan çizimlerin (parça tarifi, SVG, DXF) 30 günden uzun
> saklanmasına ve LazerMCP'nin kendi yapay zekâ modelini geliştirmek için kullanılmasına
> izin veriyorum. İzin vermezsem de hizmeti aynı şekilde kullanırım. İznimi istediğim zaman
> hesap sayfasından geri alabilirim.
>
> ☐ 18 yaşından büyüğüm.

**Ayrıntı:**

1. **Ne kullanılır:** İstek metni, ölçüler, malzeme, parça tarifi, SVG/DXF çizimi, kontrol
   sonucu ve varsa kesim geri bildiriminiz.
2. **Ne kullanılmaz:** Hesap bilgileriniz ve yüklediğiniz fotoğraflar. Ad, e-posta, telefon,
   adres ve okul adı gibi bilgiler kayıttan önce ayıklanır. Ayıklama her durumu yakalayamayabilir;
   isteğinize ve kazınacak yazılara kişisel bilgi yazmamanızı öneririz.
3. **Neden:** Yalnızca LazerMCP'nin çizim modelini eğitmek ve ölçmek. Veri satılmaz.
4. **Ne kadar süre:** İznin geri alınmasına kadar, en fazla [süre].
5. **İzin vermezseniz:** Çizim kayıtlarınız son değişiklikten 30 gün sonra silinir ve eğitime girmez.
   Hizmette ve kotada hiçbir fark olmaz.
6. **Geri alma:** Eğitim kayıtlarınız [süre] içinde silinir ve sonraki eğitimlere girmez.
   Daha önce eğitilmiş bir modelin öğrendikleri tek tek geri alınamaz.
7. **Kimler kapsam dışı:** 18 yaşından küçükler, okul hesapları, hesapsız kullanıcılar ve
   bu izinden önce oluşturulmuş çizimler.
8. **Hak sahipliği:** Yalnızca paylaşma hakkınız olan çizimler için izin verin. Çizimin
   hakları sizde kalır; bize yalnızca yukarıdaki amaçla kullanma izni verirsiniz.

---

## 3. English consent text (draft)

> ☐ I allow LazerMCP to keep my design requests and the resulting drawings (part recipe, SVG,
> DXF) for longer than 30 days and to use them to improve LazerMCP's own AI model. The service
> works the same if I say no. I can withdraw this at any time on my account page.

---

## 4. Yayından önce kapanması gerekenler (iç not, yayınlanmaz)

- **30 günlük silme** `migrations/0008_project_retention.sql` içinde hazır ama veritabanına
  uygulanmadı. Süre, projenin son değişikliğinden başlar. Kayıtlı projelerin SVG/DXF dosyaları projeyle birlikte silinir (0008 bunu yapacak şekilde güncellendi, 0009'dan sonra kurulmalı); geçici dosyalar 24 saatte silinir.
- **Eğitim tablosu** `migrations/0007_training_examples.sql` içinde hazır, uygulanmadı.
- İzin kutusu, geri alma, ayıklama ve silme `training_data.py` içinde. Metin değişirse
  `CONSENT_VERSION` ile hesap sayfasındaki metin de değişmeli; eski izinler o zaman geçersiz olur.
- **Sağlayıcı şartları:** Claude veya ChatGPT'nin yazdığı çizimler izinle saklanır ama
  netleşene kadar dışa aktarılmaz (`tools/export_training.py`).
- **Kaggle'a yüklenen eski eğitim dosyaları** izin geri alınınca kendiliğinden silinmez; elle silinmeli.
- **İzne karşılık:** Karar verilmedi. Metin karşılıksız varsayar.
- Hukukçuya sorulacaklar: hukuki sebepler, yurt dışına aktarım, VERBİS kaydı, 18 yaş altı ve
  okul kullanımı, AB'deki kullanıcılar için GDPR.
