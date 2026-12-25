# LaserMCP'nin kendi modelini eğitmek (sağlayıcıya para ödemeden)

Amaç: Studio AI isteklerini OpenAI ya da başka bir sağlayıcıya ödeme yapmadan, bu işe
eğitilmiş küçük bir açık kaynak modelle çizmek. Model senin bilgisayarında çalışır.

Sıfırdan model eğitilmiyor. Küçük bir açık modele, LaserMCP kontrolünün onayladığı
tasarımlar gösteriliyor. Kontrol hakem olduğu için veri elle etiketlenmiyor ve pahalı bir
öğretmen modele gerek kalmıyor: açık modelin kendisi çizer, kontrol geçerli olanları tutar,
model bunlarla eğitilir ve döngü tekrarlanır.

## Donanım

- **Mac mini (M4, 8 GB bellek):** öğretmen modeli çalıştırır, veri toplar ve eğitilen modeli
  sürekli yayında tutar. Yaklaşık 4 milyar parametreli bir modeli 4 bit sıkıştırılmış hâlde
  çalıştırır; eğitmeye belleği yetmez.
- **Kaggle ya da Google Colab:** ücretsiz GPU ile eğitim.
- **Windows laptop:** geliştirme. Aynı araçlar orada da çalışır (RTX 3050, 4 GB).

Mac mini'de tek seferlik kurulum, depo kökünden:

```bash
bash tools/local_model/setup_mac.sh
```

Aşağıdaki komutlar Windows yoluyla yazıldı; Mac'te `.venv/Scripts/python.exe` yerine
`.venv/bin/python` kullan ve uzun işlerin başına `caffeinate -i` ekle.

## Aşamalar

| # | Aşama | Nerede | Komut |
|---|---|---|---|
| 0 | Model çalıştırıcıyı (Ollama) kur, taban modeli indir | bilgisayarın | aşağıda |
| 1 | Taban ölçümü: eğitilmemiş modelin puanı | bilgisayarın | `tools/ai_eval.py --model local:lasermcp-teacher` |
| 2 | Pilot: 50 istek, kaç tanesi kontrolden geçiyor | bilgisayarın | `tools/train.py collect --count 50` |
| 3 | Asıl veri: en az 300 onaylı örnek | bilgisayarın (gece boyu) | `tools/train.py collect --count 2000` |
| 4 | Eğitim dosyaları | bilgisayarın | `tools/train.py build` |
| 5 | İnce ayar (varsayılan taban: Qwen3 4B Instruct) | Kaggle | `tools/kaggle_finetune.py` |
| 6 | Eğitilmiş modeli kur ve ölç | bilgisayarın | aşağıda |
| 7 | Döngü: eğitilmiş modeli öğretmen yapıp 3–6'yı tekrarla | | `collect --teacher local:lasermcp` |
| 8 | Yayın: yalnızca ölçüm iyiyse | Vercel + tünel | aşağıda |

Komutlar depo kökünden `.venv/Scripts/python.exe` ile çalışır. `local:` ile başlayan
modeller ücretsizdir ve `--spend` istemez.

### 0. Kurulum (bir kez)

1. Ollama'yı ollama.com adresinden kur.
2. Taban modeli indir ve LaserMCP'nin uzun istemine yetecek bağlamla kaydet:

```bash
ollama pull qwen3:4b
```

```bash
ollama create lasermcp-teacher -f tools/local_model/Modelfile.teacher
```

Başka bir taban model denemek için `Modelfile.teacher` içindeki `FROM` satırını değiştir.
Ticari kullanımdan önce seçtiğin modelin lisansını oku. Qwen3 düşünen bir modeldir:
toplama sırasında `LASERMCP_LOCAL_THINK=off` ayarla, yoksa çıktı sınırı gizli düşünmeye
harcanır.

Aynı klasöre aynı anda tek bir `collect` çalışabilir (`collect.lock`). İkinci bir collect
reddedilir. Çöken bir collect kilidi bırakırsa dosyayı elle sil.

### Hazır modeli kurmak (eğitmeden)

Eğitilmiş model projeyle birlikte gelir; ağırlıklar (2,5 GB) git'te değil, gizli Kaggle veri
setinde (`metecodes/lasermcp-model`) durur. Tek komut indirir, Ollama'ya `lasermcp` adıyla
kaydeder ve gerçek kontrolden bir tasarım geçirerek dener:

```bash
.venv/Scripts/python.exe tools/local_model/install_tuned.py
```

Stüdyo'yu bu modelle açmanın en kısa yolu (sağlayıcı anahtarı ve fatura yok):

```bash
.venv/Scripts/python.exe tools/local_model/run_studio.py --no-auth
```

Tarayıcıda `http://127.0.0.1:8765/studio` açılır; model listesinde yalnızca `LaserMCP (eğitilmiş)`
vardır. Elle ayarlamak için sunucunun çalıştığı yerde `LASERMCP_TUNED_MODEL=lasermcp` ve
`LASERMCP_TUNED_BASE_URL=http://127.0.0.1:11434/v1` ayarla; model listesine `lasermcp-tuned`
eklenir. Güncel model üçüncü turun modelidir (58 soruda 51, istek başına ~6 sn). Yalnızca
yazılı isteklerde çalışır: görsel görmez ve Stüdyo ajanının araç döngüsünü süremez.

### 6. Eğitilmiş modeli kurmak ve ölçmek

Kaggle'dan inen `lasermcp.gguf` dosyasını `tools/local_model/` içine koy:

```bash
ollama create lasermcp -f tools/local_model/Modelfile.tuned
```

Sonra bu terminalde `LASERMCP_TUNED_MODEL=lasermcp` ve
`LASERMCP_TUNED_BASE_URL=http://127.0.0.1:11434/v1` ayarlayıp ölç:

```bash
.venv/Scripts/python.exe tools/ai_eval.py --model lasermcp-tuned
```

### 8. Yayın

Vercel senin bilgisayarına doğrudan ulaşamaz; arada anahtarlı bir kapı ve bir tünel var:

```
canlı site (Vercel) → ngrok sabit adres → tunnel_proxy.py (127.0.0.1:8790, anahtar ister) → Ollama
```

1. Anahtar: `python tools/local_model/tunnel_proxy.py --new-key` (`.env`'e yazar).
2. ngrok: hesap aç, `ngrok config add-authtoken ...`, panelden ücretsiz sabit adresi al ve
   `.env`'e `LASERMCP_TUNNEL_URL=https://<adres>` yaz. ngrok en az 3.29 olmalı (`ngrok update`).
3. Windows'la başlasın: `powershell -ExecutionPolicy Bypass -File tools\local_model\start_tunnel.ps1 -Install`.
   Betik kapıyı ve tüneli açar, dakikada bir bakar, kapananı yeniden başlatır
   (kayıt: `output/start_tunnel.log`). Kaldırmak için `-Uninstall`.
4. Vercel (Production): `LASERMCP_TUNED_MODEL=lasermcp`,
   `LASERMCP_TUNED_BASE_URL=https://<adres>/v1`, `LASERMCP_LOCAL_API_KEY=<.env'deki değer>`;
   sonra yeni bir yayın (ayarlar yalnızca sonraki yayınlara geçer). Varsayılan model olması için
   `LASERMCP_LLM_DEFAULT_MODEL=lasermcp-tuned`.

Bilgisayar kapalı ya da uykudayken bu model "LLM HTTP 404" verir; diğer modeller etkilenmez.

### 9. Görseller: önce bak, sonra planla

Eğitilmiş model yalnız yazı okur. Stüdyo'da bu model seçiliyken resim eklenirse
(`vision_look.py`):

```
resim → yerel görsel model (qwen3-vl:4b-instruct) → "400x200x600 mm 4 raflı kitaplık" → lasermcp → kontrol → DXF
```

Görsel model resmin ne olduğunu, üstünde yazan ölçüleri, raf/bölme sayısını ve kazınacak
yazıyı tek bir istek cümlesine döker; tasarımı yine eğitilmiş model yapar. Logo, figür ya da
siluet gibi düz motifler ("art") eskisi gibi iz sürülür. Kurulum:

1. `ollama pull qwen3-vl:4b-instruct` (3,3 GB). "Düşünen" `qwen3-vl:4b` değil: gizli
   akıl yürütmesi cevaba yer bırakmıyor.
2. `.env` ve Vercel'e `LASERMCP_VISION_MODEL=qwen3-vl:4b-instruct`. Adres ve anahtar
   eğitilmiş modelinkiyle aynı; kapı bu modele de izin verir (kapıyı yeniden başlat).

Ölçüm: `tools/vision_eval/make_synthetic.py` ölçüleri bilinen çizim, el çizimi ve kesim
planı resimlerini üretir; `tools/vision_eval.py --model studio` her resmi Stüdyo'nun
çağırdığı fonksiyondan geçirip puanlar.

## Nasıl çalışır

- **İstekler** (`tools/train_prompts.py`): 60 nesne türü, ölçü, özellik ve Türkçe/İngilizce
  ifade birleşimlerinden binlerce farklı istek. Ölçüm setindeki istekler ve şablonun ya da
  düz kutu motorunun zaten çizdiği istekler eğitim setine girmez.
- **Toplama** (`collect`): Her isteği öğretmene çizdirir, canlıdaki aynı otomatik
  düzeltmeyi uygular ve yalnızca kontrolden geçeni `output/train/examples.jsonl` dosyasına
  yazar. Düzeltilen taslaklar ayrıca "reddedilen taslak + kontrol notu → düzeltilmiş
  taslak" örneği olur. Durdurulup yeniden başlatılabilir.
- **Sadakat filtresi** (`train.quality_problems`): Kontrol yalnızca parçanın kesilip
  birleşebileceğini kanıtlar. Kontrolden geçse bile şu taslaklar eğitime girmez: sistem
  istemindeki örneği kopyalayan, yazılan ölçüyü ya da yazıyı yok sayan, stand, raf, sandalye,
  köprü ya da düzenleyici için tek bir kutu çizen, 3B bir nesne için tek bir düz levha çizen,
  istenen bölme/raf/çekmece/delik/kapak/tekerlek/desen/rakamı içermeyen ve bozuk ya da sıfır
  ölçülü parça taşıyan taslaklar. Kesim türü de doğru olmalı: vida için en az 2 yuvarlak delik,
  pencere/LCD için bir yuva, USB/giriş için port ya da yuva, havalandırma için en az 3 kesim,
  sap için el yuvası ya da ek parça. `build` aynı kuralı eski satırlara da uygular.
- **Kısa sistem istemi**: Eğitilmiş model grameri örneklerden öğrenir; hem eğitimde hem
  kullanımda gramersiz kısa istem kullanılır (`llm_client.tuned_system_prompt`). Bu istem
  değişirse model yeniden eğitilmelidir.

## Kullanıcı çizimleri (yalnızca izinle)

Hesap sayfasında izin veren bireysel kullanıcıların kontrolden geçen çizimleri
`lasermcp_training_examples` tablosuna yazılır (`training_data.py`). Her `build` öncesi çalıştır:

```bash
.venv/Scripts/python.exe tools/export_training.py
```

- `output/train/synthetic_users.jsonl`: parça tarifi olan örnekler; `train.py build` bunu kendiliğinden okur.
- `output/train/user_drawings/`: yüklenen çizimler (SVG + DXF). Bugünkü model parça tarifiyle
  eğitildiği için `build` bunları kullanmaz; ayrı bir dönüştürme gerekir.
- Dosyalar her seferinde baştan yazılır, böylece izni geri alınan kayıtlar düşer.
- Claude/ChatGPT'nin yazdığı ya da yazanı bilinmeyen çizimler çıkmaz. Şartlar uygunsa `--include-providers`.

## Karar kuralları

- Pilotta 50 istekten 5'ten azı geçiyorsa taban model bu iş için fazla zayıftır: başka bir
  taban model dene. Döngüyü çok az örnekle başlatmak modeli yalnızca en basit tasarımlara
  alıştırır.
- Eğitimden önce `examples.jsonl` içinden 20 örneği Studio'da aç. Kontrolden geçmek "iyi
  tasarım" demek değildir.
- 300 örneğin altında eğitime başlama.
- Eğitilmiş model ölçüm setinde eğitilmemiş hâlini açıkça geçmiyorsa yayına alma.

## Bilinmeyenler

- İlk pilotlar (14 Kasım 2026, istek başına 20'şer, `output/train_cmp/`): kontrolden geçme
  oranı qwen3:4b'de %62, phi4-mini'de %21, qwen3.5:4b'de %6 oldu. Sadakat filtresi
  sonradan uygulandığında qwen3:4b'nin 25 satırından yalnızca 1'i (kapaklı Arduino kutusu), phi4'ün 4 satırından
  hiçbiri kaldı. Geri kalanların çoğu doğru ölçüde düz bir kutuydu. Gerçek verim düşük:
  300 iyi örnek için binlerce istek gerekebilir.
- Hız: tahminen istek başı 30–90 saniye, yani 2000 istek birkaç gece sürebilir.
- İlk tam tur (16 Kasım 2026): öğretmen qwen3:8b, 1927 istekten 380 örnek (%20). Örneklerin
  hepsi tek kutu ya da tek levha; çok parçalı hiç örnek yok. Filtre sonrası 351 eğitim + 40
  doğrulama satırı, Kaggle T4'te Qwen3-4B Instruct, 3 tur, yaklaşık 20 dakika. 58 soruluk
  ölçüm: ücretsiz planlayıcı 24, eğitilmemiş qwen3:8b 28, **eğitilmiş model 34** (istek
  başına 4–10 sn). Model `metecodes/lasermcp-model`, adaptör `metecodes/lasermcp-lora`
  (gizli Kaggle veri setleri).
- İkinci tur (16 Kasım 2026): `tools/synth_multipart.py` ile kontrolden geçen 300 çok parçalı
  örnek (kitaplık, raf, sehpa, bölmeli düzenleyici) eklendi; 621 eğitim satırı, 63 dakika.
  Sonuç **32/58**, ilk modelden (34) iyi değil. Model çok parçalı çizmeyi deniyor ama panel
  koordinatlarını yanlış hesaplıyor (dik olmayan birleşim, hizasız dil-yuva) ve aile dışı
  isteklerde (telefon standı, eğimli stand) aynı kalıbı yanlış yere uyguluyor. Varsayılan
  `lasermcp` ilk model olarak kaldı; ikincisi `lasermcp-v2`. Eğitim `kaggle kernels push`
  ile tarayıcısız çalışır (output/kaggle_kernel).
- Üçüncü tur (16 Kasım 2026): model koordinat yazmak yerine kalıp seçiyor. `panel_kits.py`
  üç kalıp türü ekler (`shelf_unit`, `bench`, `organizer`); paneller, parmak geçmeler ve
  dil-yuvalar kodla hesaplanır. Aynı 300 çok parçalı istek kalıp biçiminde yeniden üretildi
  (örnek başına ~316 karakter). Sonuç **41/58 (%71)**, istek başına ortalama 6 sn. Varsayılan
  `lasermcp` artık bu model; öncekiler `lasermcp-v1` ve `lasermcp-v2`. Kalan hatalar:
  çekmeceli tasarımlar, düz tek parçalar için hiç parça çizmeme, kutu duvarından taşan yuvalar.
- Kod onarımları (17 Kasım 2026): yazı sığdırma, yuva içindeki deliği silme, saklama
  isteklerini koddan kurma ve düz plakayı tek parça sayan ölçüm. Aynı üçüncü tur modeli
  **51/58 (%88)** oldu.
- Dördüncü tur (17 Kasım 2026): `tools/synth_weak.py` ile 240 örnek eklendi (ekranlı kutu,
  kartvizitlik, tutucu, saksı kılıfı, robot ve devre tabanı). Toplam 838 eğitim ve 93
  doğrulama satırı kullanıldı, eval_loss 0.29 çıktı. Sonuç **42/58**: tutucularda 11'den 4'e
  düştü, çok parçalı isteklere tek düz plaka çiziyor. Terfi ettirilmedi; `lasermcp-v4`
  olarak duruyor, varsayılan hâlâ üçüncü tur. Ders: düz plaka örnekleri çok parçalı
  tutucuları bastırıyor. Tek parçalı örnekleri azaltıp tutucuları kalıp (`organizer`)
  biçiminde çoğaltmak gerekiyor.
- Kaggle'da indirme: notebook panelinden ve veri seti sayfasından tarayıcıyla inmedi.
  Çalışan yol: notebook'ta `kagglehub.dataset_upload`, bilgisayarda `kaggle datasets
  download` (anahtar `~/.kaggle/access_token`).
- Qwen3 sohbet şablonu eğitimde her cevabın önüne boş bir düşünme bloğu koyar. GGUF içindeki
  şablon bunu kullanımda koymadığı için model cevaba `</tool_call>` ile başlıyordu. Çözüm:
  GGUF'tan `tokenizer.chat_template` silinir (`gguf-new-metadata --remove-metadata
  tokenizer.chat_template`), `Modelfile.tuned` içindeki şablon bloğu kendisi ekler.
- Küçük bir model büyük ihtimalle gpt-4o-mini kadar iyi olmayacak. Hedef, ücretsiz yerel
  planlayıcıdan belirgin iyi olması.

## Ücretli alternatif

Aynı araçlar bir sağlayıcı modeliyle de çalışır (`collect --teacher gpt-5.5 --spend`,
`start --spend`). Bu yol sağlayıcıya ödeme gerektirir ve bu planın parçası değildir.
