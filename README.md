<p align="center">
  <img src="assets/logo-512.png" width="96" alt="RemindMe">
</p>

<h1 align="center">RemindMe</h1>

<p align="center">Neyi çalıştığını ve nerede kaldığını unutma.<br>
Windows için ders takip ve çalışma uygulaması.</p>

---

## Neler yapar?

- **Kaldığın yerden devam:** YouTube playlistleri, ders klasörleri ve kitaplar tek kütüphanede; tek tıkla kaldığın video ya da sayfa açılır.
- **Otomatik takip:** Hangi derse ne kadar çalıştığını kendisi sayar; izlediğin videoları tamamlandı olarak işaretler.
- **Sınav takvimi:** Akademik takvim PDF'ini okur, sınavlara kaç gün kaldığını renkli kartlarla gösterir, hatırlatır.
- **PDF editörü:** Vurgula, not al, çiz; koddan grafik ve Gantt şeması ekle, işaretlerinden ders özeti çıkar.
- **Mini pencereler:** Her zaman üstte kalan ders kartı ve çalan müzik kontrolü.
- **Ekran kilidi, notlar, geçmiş** ve açık / koyu / buğulu cam temalar.

## Kurulum

Windows 10 / 11 ve [Python 3.11+](https://www.python.org/downloads/) gerekir.

```
git clone https://github.com/akbogaismaill/RemindMe.git
cd RemindMe
pip install -r requirements.txt
```

## Çalıştırma

```
pythonw app.py
```

Pencereyi kapatınca uygulama sistem tepsisinde çalışmaya devam eder; tamamen kapatmak için tepsi simgesine sağ tıkla.

## Kullanım

1. **Ders ekle:** Kütüphanedeki **+** kartına tıkla; playlist bağlantısını yapıştır, bir klasör seç ya da kitap ekle.
2. **Çalış:** **Şimdi Çalış** sayfasında **Devam et**'e bas, kaldığın yer açılsın.
3. **Takvimi ekle:** **Takvim** sayfasına okulunun akademik takvim PDF'ini sürükle.
4. **Ayarla:** Tema, dil, kilit parolası ve takip edilecek uygulamalar **Ayarlar**'da.

> **Varsayılan ekran kilidi parolası:** `remindme`
> İlk açılışta bu parola ile gelir. **Ayarlar > Ekran kilidi > Parolayı değiştir** bölümünden değiştirmen önerilir.

| Kısayol           | İşlev         |
| ------------------ | --------------- |
| `Ctrl + N`       | Ders ekle       |
| `Ctrl + K`       | Ara             |
| `Ctrl + J`       | Notlar          |
| `Ctrl + Alt + L` | Ekranı kilitle |

## Gizlilik

Tüm veriler yalnızca kendi bilgisayarında tutulur, hiçbir yere gönderilmez.

## Lisans

© 2026 0x73. Tüm hakları saklıdır. Ayrıntılar için [LICENSE.txt](LICENSE.txt).
