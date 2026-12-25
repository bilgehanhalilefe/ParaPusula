# Telefon sürümünü internete koymak

İki yol var. Önce birincisiyle dene, beğenince ikincisiyle kalıcı yap.

## 1. Hemen dene: `telefon.bat`

Bilgisayarın açık kaldığı sürece çalışır; hesap açmak gerekmez.

1. Klasördeki **`telefon.bat`** dosyasına çift tıkla. İlk seferde eksik paketleri kurar,
   birkaç dakika sürebilir.
2. Siyah pencere **cloudflared** kurulsun mu diye sorar. Bu, Cloudflare'in ücretsiz
   programıdır; bilgisayarındaki uygulamaya geçici bir https adresi verir. **E** yazıp
   Enter'a bas. Windows izin isterse onayla.
3. Tarayıcıda bir karekod açılır. iPhone'un kamerasını tut, çıkan bağlantıya dokun. Sayfa
   açılmazsa yarım dakika bekleyip yeniden dene; adres yeni olduğu için gecikebilir.
4. Uygulamadaki **Menü → Telefona kur** adımlarını izle.

Adres her açılışta değişir. Pencereyi kapatınca telefondaki uygulama yalnızca son
gördüklerini gösterir. Sunumda kullanacaksan pencereyi sunum bitene kadar kapatma ve
uygulamayı telefona o gün kur.

## 2. Kalıcı adres: Vercel ve Neon

İkisinin de ücretsiz planı bu proje için yeterlidir. Bilgisayarın kapalıyken de çalışır.
Yaklaşık 20 dakika sürer.

### a) Projeyi GitHub'a koy

1. [github.com](https://github.com) hesabı aç.
2. [GitHub Desktop](https://desktop.github.com) kur, **File → Add local repository** ile
   ParaPusula klasörünü seç.
3. Solda yeni dosyalar listelenir. Alttaki **Summary** kutusuna "Telefon sürümü" yaz ve
   **Commit** düğmesine bas. Bu adım atlanırsa telefon sürümü GitHub'a gitmez.
4. Üstteki **Publish repository**'ye bas. **Keep this code private** işaretli kalsın.

`data/` klasörü `.gitignore` içinde olduğu için kendi kayıtların yüklenmez.

### b) Vercel'e aktar

1. [vercel.com](https://vercel.com) adresine GitHub hesabınla gir, **Hobby** planını seç.
2. **Add New → Project** ile ParaPusula deposunu bul, **Import**'a bas.
3. Ayarları değiştirme, **Deploy**'a bas. `vercel.json` ve `pyproject.toml` gerekeni söylüyor.

Bu ilk yayında uygulama "Sunucu hazır değil" der, çünkü henüz veritabanı yok.

### c) Veritabanını bağla

1. Vercel'de projeyi aç, **Storage** sekmesine gir, **Create Database** ile **Neon**'u seç.
2. Bölge olarak **Frankfurt**'u, plan olarak ücretsiz olanı seç, bir ad ver.
3. **Connect Project** adımında ParaPusula projesini seç. Vercel `DATABASE_URL`
   değişkenini kendisi ekler.
4. **Deployments** sekmesinde son yayının yanındaki üç noktadan **Redeploy**'a bas.

### d) Telefona kur

1. Projenin `https://….vercel.app` adresini iPhone'da **Safari** ile aç.
2. Hesap aç, kurtarma kodunu sakla.
3. **Menü → Telefona kur** adımlarını izle, sonra ana ekrandaki simgeden açıp giriş yap.
4. **Bildirimler → Bildirimleri aç**. Birkaç saniye içinde deneme bildirimi gelmeli.

### Bilgisayardaki kayıtlarını taşı

Masaüstü sürümünde **Ayarlar → Veri ve yedekler**'den JSON yedeğini indir, telefonda
**Menü → Yedek yükle** ile aç.

## Bilmen gerekenler

- **Sabah bildirimleri** 9 ile 10 arasında gelir. Vercel'in ücretsiz planı zamanlanmış işi
  günde bir kez ve saat içinde herhangi bir dakikada çalıştırır. Limit uyarısı beklemez,
  harcamayı kaydettiğin anda gelir.
- **İlk açılış** bir süre kullanılmayınca birkaç saniye gecikebilir; ekranda bu sırada
  telefondaki son kayıtlar görünür.
- **Verin artık internette.** Bilgisayar sürümündeki "hiçbir şey internete gitmez" cümlesi
  telefon sürümü için geçerli değil: kayıtlar senin Neon veritabanında durur. Fiş
  fotoğrafları ise hâlâ telefondan çıkmaz.
- Kodda değişiklik yapınca GitHub Desktop'tan **Commit** ve **Push** yeterlidir; Vercel
  yeni sürümü kendisi yayınlar, telefonlar da "Yeni sürüm hazır" der.

## Sorun çıkarsa

| Belirti | Çözüm |
|---|---|
| "Sunucu hazır değil" | Veritabanı bağlanmamış ya da bağladıktan sonra yeniden yayınlanmamış (c adımı) |
| iPhone'da "Bildirimleri aç" düğmesi yok | Uygulama Safari sekmesinde açık; ana ekrandaki simgeden aç |
| Deneme bildirimi gelmiyor | iPhone'da Ayarlar → Bildirimler → ParaPusula açık mı, Odak modu kapalı mı bak |
| Fiş okuyucu inmiyor | İlk kullanımda yaklaşık 17 MB iner; kablosuz ağda dene |
| Fiş okunurken uygulama baştan açılıyor | Telefonun belleği yetmemiş. Diğer uygulamaları kapat ve yeniden çek; uygulama kendiliğinden hafif okumaya geçer |
| `telefon.bat` adres alamıyor | Okul ya da yurt ağı tüneli engelliyor olabilir; telefonunun internetini bilgisayara paylaştırıp dene |
