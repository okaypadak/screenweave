# ScreenWeave · Windows

ScreenWeave, bilgisayar prize bağlıyken 60 saniyelik hareketsizliğin ardından tüm ekranları bir saniyede %80 karartır. Fare veya klavye kullanıldığında siyah katmanı kaldırır. Monitörün fiziksel parlaklık ayarını değiştirmez.

## Derleme ve test

Depo kökünde PowerShell ile çalıştırın. Betik Windows .NET Framework C# derleyicisini kullanır ve uygulamayı başlatmadan testleri çalıştırır.

```powershell
.\windows\build.ps1
```

Derlenen uygulama `windows\bin\ScreenWeave.exe` konumundadır. Sistem tepsisindeki ScreenWeave simgesinden karartmayı duraklatabilir, önizleyebilir ve oturum açılışında başlatmayı seçebilirsiniz.

## Önizleme

```powershell
.\windows\bin\ScreenWeave.exe --test 5
```

Süre 2–30 saniye arasında seçilebilir. Varsayılan süre 5 saniyedir.

## Panorama ve KDE

ScreenWeave simgesine sağ tıklayıp **Panorama galerisi** üzerinden on hazır resimden birini veya yerel bir görseli seçin. Önizlemedeki kırpma konumunu ayarlayıp **Panoramayı uygula** düğmesine basın.

Üst sırada solda 2560×1080, sağda 1920×1080 Windows ekranı, sağ ekranın tam altında 1920×1080 KDE ekranı bulunmalıdır. Uygulama tek bir 4480×2160 yüzey oluşturur. Windows üstteki şeridi yayarak gösterir. Linux istemcisi yalnızca sağ alt parçayı alır. Galerideki 10 PNG, Real-ESRGAN ile 4 kat büyütüldükten sonra 4480×2160 piksele indirildi. Bu düzende hazır görselleri yeniden büyütmek gerekmez.

**Windows arka planını izle** isteğe bağlıdır. Açıkken Windows'un masaüstü kayıt defterindeki yeni yerel JPG, PNG veya BMP yolunu algılar, ortadan kırpar ve panoramaya dönüştürür. Aynı dosyanın üzerine yazılması, slayt gösterileri ve dinamik temalar desteklenmez. Paylaşım açıksa seçtiğiniz kişisel görsellerin sağ alt kısmı da aktarılır.

1. **KDE eşleştirme paketi oluştur** ile iki IPv4 adresini girin. ZIP'i gizli tutun. Anahtarlar ve resim parçaları kullanıcıya ait %LOCALAPPDATA%\EkranKarart altında kalır.
2. **KDE ile paylaş** seçeneğini açın. Windows yalnızca seçilen yerel adreste TCP 47831 üzerinden belirtilen istemciyi kabul eder. Bağlantı engellenirse yönetici PowerShell'de uygulamanın yanındaki KDE-Ag.ps1 betiğiyle yalnızca bu iki IP için Wi-Fi kuralı oluşturabilirsiniz. IP değişirse paketi ve kuralı yenileyin.
3. ZIP'i KDE dizüstüne taşıyın, klasöre çıkarın. O klasörde Python 3.9+ ve plasma-apply-wallpaperimage ile aşağıdaki komutları kullanın.

~~~sh
python3 kde.py --install
python3 kde.py --once
~~~

KDE istemcisi sonraki oturumda otomatik başlar. Aynı oturumda başlatmak için bir defa python3 kde.py --watch çalıştırın. İstemci beş saniyede bir kontrol eder ve değişiklik yoksa görüntüyü tekrar indirmez. Bağlantı kesilirse son resim kalır.

Windows'ta derlemeden sonra iki taraf arasındaki veri biçimini ağ bağlantısı açmadan test etmek için depo kökünde python -m unittest discover -s linux -p test_kde.py çalıştırın.
