<div align="center">

<img src="assets/screenweave.png" alt="ScreenWeave" width="96" />

# ScreenWeave

**Windows ve Linux (KDE Wayland) arasında fare, klavye, pano, ekran düzeni, panorama duvar kağıdı ve akıllı karartma paylaşımı.**

</div>

---

ScreenWeave, aynı yerel ağdaki Windows ve Linux bilgisayarlarınızı tek bir masaüstü deneyimi gibi bir araya getirir. Üstelik bunu ek bir harici servis veya bulut bağlantısı gerektirmeden, yalnızca eşleştirilmiş iki cihaz arasında yerel ağ üzerinden TLS ile şifrelenmiş olarak yapar.

## Özellikler

- **İki yönlü fare ve klavye paylaşımı:** Windows ↔ Linux arasında imleci ve klavye girdilerini paylaşın. Ekran kenarlarından geçiş, otomatik yeniden bağlanma, süresiz geçiş bekleme ve kalıcı portal izni desteği bulunur.
- **İki yönlü pano paylaşımı:** Kopyaladığınız metinleri Windows ve Linux arasında otomatik olarak senkronize edin (en fazla 1 MB).
- **Ekran düzeni düzenleyici ve eşitleme:** Monitörlerin boyutlarını ve göreli konumlarını getirip sürükle-bırak veya X/Y koordinatlarıyla düzenleyin; düzeni eşleştirilmiş cihazla paylaşın.
- **Ekran çözünürlüğü ve yenileme hızı yönetimi:** Windows ekranlarının sürücü tarafından bildirilen çözünürlük ve yenileme hızı modlarını inceleyin ve değiştirin. Değişiklik 15 saniye içinde onaylanmazsa önceki mod otomatik olarak geri yüklenir.
- **Panorama duvar kağıdı ve KDE senkronizasyonu:** Tek bir 4480×2160 yüzey oluşturarak üst şeridi Windows ekranlarına, sağ alt parçayı ise KDE Linux ekranına otomatik olarak aktarın. Hazır 10 yüksek çözünürlüklü panorama görseli galeride dahildir; yerel görselleri kırparak da kullanabilirsiniz.
- **Akıllı ekran karartma:**
  - **Windows:** Bilgisayar prize bağlıyken 60 saniyelik hareketsizlik sonrasında tüm ekranları 1 saniyede %95 oranında siyah bir katmanla karartır (monitörün fiziksel parlaklığını değiştirmez). Fare veya klavye hareketinde anında açılır.
  - **Linux:** Desteklenen dahili ekranlarda en fazla %1 parlaklık hedefler ve donanımın en düşük sıfır dışı parlaklık değerini uygular.
- **Güvenli yerel eşleştirme:** İki cihaz arasındaki tüm trafik yerel ağda TLS üzerinden (varsayılan port `47831`) yalnızca eşleştirilmiş IP adresleri arasında kabul edilir.
- **Tanı günlüğü ve sistem tepsisi:** Hem Windows'ta hem Linux'ta (GTK 4) sistem tepsisinden kolayca yönetilir; tepsi simgesi üzerinden sunucu/istemci arayüzüne ve ayarlara erişilebilir.

## Gereksinimler

### Windows
- Windows 10 / 11
- .NET Framework 4.x (PowerShell derleme betiği dahili C# derleyicisini kullanır)
- Yerel ağ erişimi (gerekirse TCP `47831` portu için güvenlik duvarı kuralı)

### Linux (KDE Wayland)
- Python 3.10+ (yalnızca duvar kağıdı senkronizasyonu için Python 3.9+ yeterlidir)
- `plasma-apply-wallpaperimage` (KDE Plasma)
- Sunucu rolü için `linux/requirements-server.txt` (`cryptography>=41`)
- Deneysel InputCapture / fare yakalama için GTK 4, PyGObject, `libei` ve `linux/requirements-capture.txt` (`python-libei==0.8.6`)

## Kurulum ve Derleme

### Windows

Depo kökünde PowerShell ile derleyin ve testleri çalıştırın:

```powershell
.\windows\build.ps1
```

Derlenen uygulama `windows\bin\ScreenWeave.exe` konumunda oluşturulur.

Uygulamayı kapatıp yeniden derlemek, testleri çalıştırmak ve tekrar başlatmak için:

```powershell
.\windows\restart.ps1
```

Karartma özelliğini hızlıca önizlemek için (2–30 saniye arası, varsayılan 5 saniye):

```powershell
.\windows\bin\ScreenWeave.exe --test 5
```

### Linux

Linux tarafındaki kullanıcı servislerini kurmak veya güncellemek için `linux/` klasöründe:

```sh
python3 kde.py --install
python3 kde.py --once
```

Kurulum eski verileri `~/.local/share/screenweave` dizinine taşır ve `screenweave` ile `screenweave-dim` kullanıcı servislerini etkinleştirir.

Anlık veya sürekli duvar kağıdı senkronizasyonu için:

```sh
python3 kde.py --once    # Tek seferlik kontrol
python3 kde.py --watch   # Sürekli izleme (5 saniyede bir kontrol)
```

Ek bağımlılıkları kurmak için:

```sh
# Linux TLS sunucu rolü için
pip install -r linux/requirements-server.txt

# Deneysel fare yakalama (InputCapture / libei) için
pip install -r linux/requirements-capture.txt
```

## Kullanım

### 1. Eşleştirme ve Ağ Ayarları

1. Windows sistem tepsisindeki ScreenWeave simgesine tıklayın ve **Kurulum ve paylaşım (Sunucu / İstemci)** penceresini açın (veya sağ tık → **Ayarlar**).
2. Yerel Windows ve hedef Linux IPv4 adreslerini kaydedip **KDE eşleştirme bilgilerini kopyala** seçeneğiyle dört satırlık eşleştirme bilgisini panoya alın.
3. Linux tarafında bu dört satırı yalnızca kendi kullanıcınızın okuyabileceği `~/.local/share/screenweave/pair.txt` dosyasına yapıştırın.
4. Windows tepsi menüsünden **Sunucu paylaşımı (KDE)** seçeneğini etkinleştirin.

> [!CAUTION]
> Eşleştirme metni özel bir anahtar içerir. Yalnızca kendi cihazınıza aktarın ve işlem sonrasında pano geçmişinden temizleyin.

Bağlantı Windows Güvenlik Duvarı tarafından engellenirse, yönetici PowerShell ile `windows\bin\KDE-Ag.ps1` betiğini çalıştırarak yalnızca bu iki IP için Wi-Fi kuralı oluşturabilirsiniz.

### 2. Fare, Klavye ve Pano Paylaşımı

ScreenWeave hem Windows'un hem Linux'un sunucu veya istemci rolünü üstlenmesine izin verir:

- **Windows sunucu, Linux istemci:** Windows'ta **Sunucu paylaşımı (KDE)** açıkken **Ayarlar** menüsünden ilgili fare paylaşımı izinlerini açın. Linux'taki GTK 4 penceresinden bağlanarak fare, klavye ve pano paylaşımını başlatın.
- **Linux sunucu, Windows istemci:** Linux GTK penceresinde IPv4 adreslerini girip eşleştirme bilgilerini oluşturun ve Windows'taki **Kurulum ve paylaşım** penceresine kaydedin. Linux'ta fare sunucusunu başlatın ve portal izinlerini onaylayın; ardından Windows'tan bağlanın.

> [!TIP]
> Wayland masaüstü portalı ilk kullanımda ekran/fare yakalama izni isteyebilir. Kalıcı izin verildiğinde sonraki bağlantılar çok daha hızlı kurulur.

### 3. Ekran Düzeni Eşitleme

Fare geçişinin doğru kenarlardan çalışması için iki cihazın ekran düzenini eşitleyin:

1. Sunucu çalışırken diğer cihazın ekran listesini getirin (**Linux ekranlarını getir** / **Windows monitörlerini getir**).
2. **Ekran düzeni** penceresinde ekranları sürükleyip bırakarak veya ortak X/Y konumlarını girerek yerleştirin.
3. **Kaydet ve ... gönder** seçeneğiyle düzeni karşı cihaza gönderin.

> [!NOTE]
> Ekranlardan birinin çözünürlüğü veya sistem içi konumu değişirse alıcı cihaz güvenlik için eski düzeni reddeder. Listeyi yenileyip düzeni tekrar kaydedin.

### 4. Panorama Galerisi ve Duvar Kağıdı

Windows tepsi simgesine sağ tıklayıp **Panorama galerisi** seçeneğini açın. Galerideki 10 hazır 4480×2160 görselden birini veya kendi yerel görselinizi seçin, kırpma konumunu ayarlayın ve **Panoramayı uygula** düğmesine basın.

- **Windows arka planını izle:** Açıldığında Windows masaüstü kayıt defterindeki yeni yerel JPG, PNG veya BMP duvar kağıdını algılar ve otomatik olarak panoramaya dönüştürür.
- **Varsayılan panorama düzeni:** Üst sırada solda 2560×1080 ve sağda 1920×1080 Windows ekranı, sağ ekranın tam altında ise 1920×1080 KDE ekranı.

### 5. Akıllı Karartma

- Windows tepsi menüsündeki **Karartma** alt menüsünden özelliği önizleyebilir (**Karartmayı dene (5 sn)**), ana menüden **Karartmayı duraklat** veya **Oturum açınca başlat** seçeneklerini değiştirebilirsiniz.
- Linux tarafında `screenweave-dim` kullanıcı servisi arka planda çalışarak desteklenen dahili ekranlarda karartmayı otomatik yönetir.

## Testler

Windows testleri derleme sırasında otomatik olarak çalışır:

```powershell
.\windows\build.ps1
```

Linux birim testlerini depo kökünde çalıştırmak için:

```sh
python3 -m unittest discover -s linux -p "test_*.py"
```

## Proje Yapısı

```text
screenweave/
├── assets/          # Uygulama simgeleri (.ico, .png, .svg)
├── windows/         # C# / .NET Framework masaüstü uygulaması, testler ve panoramalar
│   └── wallpapers/  # 10 hazır 4480×2160 panorama görseli
└── linux/           # Python / GTK 4 arayüzü, KDE servisi, Wayland portal ve testler
```

## Lisans

Bu depo için henüz ayrı bir lisans dosyası eklenmemiştir.
