# ScreenWeave · Windows

ScreenWeave, bilgisayar prize bağlıyken 60 saniyelik hareketsizliğin ardından tüm ekranları bir saniyede %80 karartır. Fare veya klavye kullanıldığında siyah katmanı kaldırır. Monitörün fiziksel parlaklık ayarını değiştirmez.

## Derleme ve test

Depo kökünde PowerShell ile çalıştırın. Betik Windows .NET Framework C# derleyicisini kullanır ve uygulamayı başlatmadan testleri çalıştırır.

```powershell
.\windows\build.ps1
```

Derlenen uygulama `windows\bin\ScreenWeave.exe` konumundadır. Sistem tepsisindeki ScreenWeave simgesinden karartmayı duraklatabilir, önizleyebilir ve oturum açılışında başlatmayı seçebilirsiniz.

**Fare paylaşımı** penceresinde yerel ekranı seçip sürücünün bildirdiği çözünürlük ve yenileme hızı modlarını görüntüleyebilirsiniz. Değişiklik 15 saniye içinde onaylanmazsa önceki mod geri yüklenir. Bu pencere henüz bilgisayarlar arasında fare aktarımı sağlamaz.

Linux GTK penceresinde deneysel Linux → Windows fare gönderimi bulunur. Linux'ta Python 3.10+, GTK 4/PyGObject, `libei` ve `linux/requirements-capture.txt` bağımlılığı gerekir. Windows'ta önce **KDE ile paylaş**, ardından **Deneysel: Linux'tan fare kontrolüne izin ver** açılır; Linux'ta eşleştirme dosyası ve kullanılacak kenar seçilerek deneysel paylaşım başlatılır. Portalın fare yakalama izni kullanıcı tarafından verilmelidir. Eşleşen Windows kenarından geri dönme kodu eklenmiştir; yakalama ayrıca en geç 30 saniyede bırakılır. Bu yol gerçek KDE Wayland üzerinde henüz doğrulanmadı; Windows faresinden başlatılan paylaşım ve Linux'un sunucu rolü tamamlanmadı.

Deneysel Windows → Linux denemesi için Windows tepsi menüsünde **Deneysel: Windows faresinin Linux'a gönderimine izin ver** açılır. Linux GTK penceresindeki **Windows faresini al** seçeneğinde otomatik kenar geçişi seçilirse kayıtlı düzen ve portalda bütün Linux monitörlerinin seçilmesi gerekir. Windows tarafı düzenin kendi ekranlarıyla eşleştiğini kontrol eder. Otomatik seçim kapalıysa fare hemen yakalanır. Aktif yakalama en fazla 30 saniye sürer. Bu yol gerçek cihazlarda doğrulanmamıştır.

Linux sunucu rolünün deneysel yolu için Linux GTK penceresinde Linux ve Windows IPv4 adresleri girilip Linux eşleştirme bilgileri oluşturulur. Windows'ta **Fare paylaşımı → Linux eşleştirme** penceresine dört satır kaydedilir. Linux'ta monitör seçimi izni etkinleştirilip **Linux fare sunucusunu başlat** seçilir; portalda tüm hedef monitörler seçildikten sonra Windows'ta ekran düzeni kaydedilir ve **Linux sunucusuna bağlan** seçilir. Otomatik mod kayıtlı komşu kenarda geçişi ve geri dönüşü dener; fare düğmesi basılıyken geri dönmez. Yakalama başladıktan sonra en fazla 30 saniye, kenar bekleme oturumu ise en fazla beş dakika sürer. Linux tarafında `linux/requirements-server.txt` bağımlılığı gerekir. İki cihaz arasında henüz test edilmemiştir.

Linux sunucu rolünde Linux faresini Windows'ta kullanmak için Linux'ta sunucuyu başlatmadan önce **Eşleştirilmiş Windows'a Linux faresini göndermeye izin ver** seçilir; geçiş kenarı ve eşitlenmiş ekran düzeni hazırlanır. Windows'ta **Linux faresini al** seçeneği bağlantıyı açar ve Linux masaüstü portalı fare yakalama izni ister. Ekranların güncel konumu kayıtlı düzenle uyuşmuyorsa bağlantı reddedilir.

Linux fare sunucusu açıkken Windows **Fare paylaşımı** penceresindeki **Linux ekranlarını getir** ile Linux oturumunun mantıksal ekran boyutları ve konumları listelenebilir. GTK bu listede ana ekran bilgisini sağlamaz.

Bu listeden sonra Windows'ta **Ekran düzeni** açılarak ekranlar sürüklenebilir. Her iki düzenleyicideki **Kaydet ve ... gönder** seçeneği, eşleştirilmiş sunucu açıksa düzeni diğer cihaza gönderir; alıcı kendi ekranları değişmişse düzeni reddeder. Eşitleme otomatik değildir.

Linux penceresinde önce **Windows monitörlerini getir**, sonra **Ekran düzenini ayarla** seçilir. Ekranlar sürüklenerek veya ortak X/Y konumları girilerek yerleştirilir; uzak ekrana komşu olmayan kenarlarda yakalama yapılmaz. Yerel veya uzak ekranların boyutu ya da sistem içi konumu değişirse liste yenilenip düzen tekrar kaydedilmelidir. Deneysel geçiş, portalın bildirdiği geçiş noktasından uzak imlecin giriş konumunu hesaplar; portal geçiş noktasını bildirmiyorsa oturum güvenli biçimde kapanır. Panorama henüz bu düzeni kullanmaz.

## Önizleme

```powershell
.\windows\bin\ScreenWeave.exe --test 5
```

Süre 2–30 saniye arasında seçilebilir. Varsayılan süre 5 saniyedir.

## Panorama ve KDE

ScreenWeave simgesine sağ tıklayıp **Panorama galerisi** üzerinden on hazır resimden birini veya yerel bir görseli seçin. Önizlemedeki kırpma konumunu ayarlayıp **Panoramayı uygula** düğmesine basın.

Üst sırada solda 2560×1080, sağda 1920×1080 Windows ekranı, sağ ekranın tam altında 1920×1080 KDE ekranı bulunmalıdır. Uygulama tek bir 4480×2160 yüzey oluşturur. Windows üstteki şeridi yayarak gösterir. Linux istemcisi yalnızca sağ alt parçayı alır. Galerideki 10 PNG, Real-ESRGAN ile 4 kat büyütüldükten sonra 4480×2160 piksele indirildi. Bu düzende hazır görselleri yeniden büyütmek gerekmez.

**Windows arka planını izle** isteğe bağlıdır. Açıkken Windows'un masaüstü kayıt defterindeki yeni yerel JPG, PNG veya BMP yolunu algılar, ortadan kırpar ve panoramaya dönüştürür. Aynı dosyanın üzerine yazılması, slayt gösterileri ve dinamik temalar desteklenmez. Paylaşım açıksa seçtiğiniz kişisel görsellerin sağ alt kısmı da aktarılır.

1. **KDE eşleştirme bilgilerini kopyala** seçeneği, paylaşım açıkken de dört satırı panoya kopyalar. İlk kullanımda adresleri kaydedin. Adresleri sonradan değiştirmek için paylaşımı kapatıp **KDE ağ ayarları** menüsünü açın. Pano metni özel eşleştirme anahtarı içerir. Yalnızca kendi cihazınıza aktarın ve pano geçmişinden temizleyin.
2. **KDE ile paylaş** seçeneğini açın. Windows yalnızca seçilen yerel adreste TCP 47831 üzerinden belirtilen istemciyi kabul eder. Bağlantı engellenirse yönetici PowerShell'de uygulamanın yanındaki KDE-Ag.ps1 betiğiyle yalnızca bu iki IP için Wi-Fi kuralı oluşturabilirsiniz. IP değişirse adresleri ve kuralı güncelleyin. Windows IP adresi değiştiyse bilgileri yeniden kopyalayın.
3. Linux’ta kurulu istemci için dört satırı yalnızca kendi kullanıcınızın okuyabildiği ~/.local/share/screenweave/pair.txt içine yapıştırın. İlk kurulumda depo içindeki linux/ klasöründe pair.txt oluşturup dört satırı yapıştırın. Python 3.9+ ve plasma-apply-wallpaperimage bulunan KDE oturumunda aynı klasörde çalıştırın.

~~~sh
python3 kde.py --install
python3 kde.py --once
~~~

KDE istemcisi sonraki oturumda otomatik başlar. Aynı oturumda başlatmak için bir defa python3 kde.py --watch çalıştırın. İstemci beş saniyede bir kontrol eder ve değişiklik yoksa görüntüyü tekrar indirmez. Bağlantı kesilirse son resim kalır.

Windows'ta derlemeden sonra iki taraf arasındaki veri biçimini ağ bağlantısı açmadan test etmek için depo kökünde python -m unittest discover -s linux -p test_kde.py çalıştırın.

Linux karartması, desteklenen dahili ekranlarda en fazla %1 parlaklık hedefler; donanımın en düşük sıfır dışı parlaklık değeri uygulanır. Mevcut Linux kurulumunu güncellemek için güncel `linux/` klasöründe `python3 kde.py --install` çalıştırın. Kurulum eski verileri `~/.local/share/screenweave` altına taşır ve `screenweave` ile `screenweave-dim` kullanıcı servislerini etkinleştirir.
