# 📸 Fotoğraf Düzenleme Stüdyosu

Bu proje, Python programlama dili ve OpenCV kütüphanesi kullanılarak geliştirilmiş, kullanıcıların fotoğraflar üzerinde farklı düzenleme ve görüntü işleme işlemleri gerçekleştirmesini sağlayan etkileşimli bir uygulamadır. Streamlit ile geliştirilen kullanıcı dostu arayüz sayesinde fotoğraflara filtre uygulanabilir, renk kanalları incelenebilir, görüntü iyileştirme ve gürültü giderme işlemleri yapılabilir.

---

## 🎬 Uygulama Tanıtım Videosu

Uygulamanın arayüzünü ve özelliklerinin kullanımını gösteren tanıtım videosuna aşağıdaki bağlantıdan ulaşabilirsiniz.

[▶️ Fotoğraf Düzenleme Stüdyosu – Tanıtım Videosu](demo/uygulama_tanitim.mp4)

---

## 🛠️ Teknik Özellikler

- **Programlama Dili:** Python 3.11
- **Arayüz:** Streamlit
- **Görüntü İşleme:** OpenCV
- **Sayısal İşlemler:** NumPy
- **Grafik ve Histogram:** Matplotlib
- **Görüntü Yönetimi:** Pillow (PIL)
- **Webcam İşlemleri:** Streamlit-WebRTC ve PyAV

---

## ✨ Uygulama Özellikleri

- **Işık ve Görüntü Ayarları:** Parlaklık, kontrast ve gamma ayarları.
- **Renk İşlemleri:** RGB ve HSV renk uzayları, renk kanallarının ayrı ayrı incelenmesi ve gri tonlama.
- **Kırpma ve Boyutlandırma:** Fotoğraf kırpma, yeniden boyutlandırma, döndürme ve aynalama.
- **Histogram İşlemleri:** Histogram görüntüleme, histogram eşitleme ve CLAHE ile görüntü iyileştirme.
- **Efektler:** Keskinleştirme, eskiz ve karikatür efektleri.
- **Gürültü ve Temizleme:** Gaussian ve Salt-Pepper gürültüsü ekleme, farklı filtrelerle gürültü giderme ve PSNR karşılaştırması.
- **Webcam ile Canlı Filtreleme:** Kamera üzerinden canlı görüntüye filtre uygulama ve görüntü yakalama.
- **Geri Al / Yinele:** Yapılan düzenlemeler arasında geçiş yapma.
- **Toplu İşlem:** Birden fazla fotoğraf üzerinde aynı anda işlem gerçekleştirme.
- **Kaydetme:** Düzenlenen fotoğrafları bilgisayara indirme.

---

## 📂 Proje Yapısı ve Modüller

```text
foto_filtre_studyo/
│
├── app.py
├── README.md
├── .gitignore
├── resim.jpg
│
├── notebooks/
│   └── yontemler.ipynb
│
├── demo/
│   └── uygulama_tanitim.mp4
│
└── .venv/
```

### 1. app.py (Uygulamanın Ana Dosyası)

Uygulamanın giriş noktasıdır. Streamlit arayüzünü oluşturur ve fotoğraf düzenleme işlemlerini yönetir.

### 2. Görüntü İşleme İşlemleri

OpenCV ve NumPy kullanılarak fotoğraflar üzerinde renk dönüşümleri, filtreleme, kırpma, boyutlandırma, döndürme ve görüntü iyileştirme işlemleri gerçekleştirilir.

### 3. Histogram ve Görüntü Analizi

Matplotlib kullanılarak görüntü histogramları oluşturulur. Histogram eşitleme ve CLAHE yöntemleriyle görüntü iyileştirme işlemleri yapılır.

### 4. Webcam ve Toplu İşlem

Streamlit-WebRTC aracılığıyla canlı kamera görüntüsü üzerinde filtreleme yapılır. Toplu işlem özelliği ile birden fazla fotoğrafa düzenleme uygulanabilir.

### 5. Jupyter Notebook

`notebooks/yontemler.ipynb` dosyasında görüntü işleme yöntemleri ayrı ayrı uygulanmış ve sonuçları incelenmiştir.

---

## 🚀 Nasıl Çalıştırılır?

Projeyi bilgisayarınıza indirmek için aşağıdaki adımları izleyin.

**1. Projeyi bilgisayarınıza indirin:**

```bash
git clone https://github.com/hazallguc/foto_filtre_studyo.git
```

**2. Proje klasörüne girin:**

```bash
cd foto_filtre_studyo
```

**3. Gerekli kütüphaneleri yükleyin:**

```bash
pip install streamlit opencv-python numpy matplotlib pillow streamlit-cropper streamlit-webrtc av
```

**4. Uygulamayı başlatın:**

```bash
python -m streamlit run app.py
```

Uygulama tarayıcıda açıldığında fotoğraf yükleyerek düzenleme işlemlerine başlayabilirsiniz.

---

*Bu proje, görüntü işleme tekniklerini ve Python programlama becerilerini uygulamalı olarak geliştirmek amacıyla akademik çalışma kapsamında hazırlanmıştır.*
