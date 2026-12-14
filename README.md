# Proje 5.3: İkinci El EV Batarya Sağlık Skoru (SoH) ve Değerleme Formu

**Kurum:** Bursa Uludağ Üniversitesi — Gemlik Asım Kocabıyık Meslek Yüksekokulu (GAKMYO)  
**Bölüm:** Hibrid ve Elektrikli Taşıtlar Teknolojisi (HEMTT) — 2026-27 Güz Dönemi  
**Proje Yürütücüleri:**
* **332680030** — Derviş Ahmet ÇELEBİ
* **332680031** — Yusuf Burak YILMAZ

**Canlı Uygulama Linki (Streamlit Community Cloud):** *(Deploy sonrası `.streamlit.app` linkinizi buraya yapıştırın)*

---

## 1. Projenin Adı ve Amacı

**Proje Adı:** İkinci El EV Batarya Sağlık Skoru (SoH) ve Değerleme Formu  

İkinci el elektrikli araç (EV) pazarında aracın toplam değerinin yaklaşık **%35'ini** yüksek voltajlı (HV) batarya paketi oluşturmaktadır. Geleneksel oto ekspertiz merkezlerinde içten yanmalı araçlar için motor/şanzıman testleri oturmuş olsa da, elektrikli araçlarda batarya sağlık durumu (**SoH — State of Health**) ve geçmiş şarj alışkanlıklarının yarattığı kapasite kaybı hızlı ve standart biçimde raporlanamamaktadır.

Bu yazılım; aracın **yaşı, kilometresi, DC hızlı şarj oranı, yüksek güç (>100 kW) kullanım sıklığı, iklim/sıcaklık geçmişi ve aşırı SoC (%0/%100) park alışkanlıklarına** göre bataryanın kalan sağlık yüzdesini tahmin eder, **Global Battery Alliance (GBA)** Batarya Pasaportu özeti üretir, batarya kaynaklı **ikinci el değer kaybını (TL)** hesaplar ve tek sayfalık yazdırılabilir renkli **HTML/PDF ekspertiz karnesi** basar. Ayrıca SoH **%70 üretici garanti sınırının** altına düştüğünde görsel **Kritik Eşik Aşımı Alarmı** tetikler.

---

## 2. Kullanılan Açık Veri Kaynağı

* **Birincil Araştırma Kaynağı:** [Geotab EV Battery Health & Degradation Study](https://www.geotab.com/blog/ev-battery-health/) (22.700+ elektrikli araç gerçek saha telemetri verisi)
* **Standart Referansı:** Global Battery Alliance (GBA) Batarya Pasaportu & AB 2023/1542 Batarya Regülasyonu
* **Proje Veri Dosyası:** `data/ornek_veri.csv` (Türkiye'de yaygın 5 elektrikli araç modeli ve Geotab kıyaslama parametreleri)

**`data/ornek_veri.csv` Veri Sütunları:**
| Sütun Adı | Açıklama | Birim / Format |
| :--- | :--- | :--- |
| `profil_adi` | Arayüzde seçilen hazır araç profil adı | Metin |
| `marka_model` | Araç marka ve model bilgisi | Metin |
| `batarya_kimyasi` | Hücre kimyası (NMC / LFP / NCA) | Metin |
| `nominal_kapasite_kwh` | Fabrika çıkışı kullanılabilir batarya kapasitesi | kWh |
| `wltp_menzil_km` | Fabrika WLTP karma menzil değeri | km |
| `emsal_piyasa_fiyati_tl` | Emsal ikinci el piyasa baz fiyatı | TL |
| `geotab_yillik_ac_kayip_yuzde` | Geotab ideal AC şarj yıllık kapasite kaybı (%1.5) | % / yıl |
| `geotab_yillik_ort_kayip_yuzde` | Geotab filo ortalama yıllık kapasite kaybı (%2.3) | % / yıl |
| `geotab_yillik_dc_kayip_yuzde` | Geotab sık >100 kW DC şarj yıllık kaybı (%3.0) | % / yıl |
| `garanti_esigi_soh` | Üretici batarya garanti alt sınırı (%70) | % |

---

## 3. Nasıl Çalıştırılır?

```bash
pip install -r requirements.txt
streamlit run app.py
```

Komut çalıştırıldıktan sonra uygulama tarayıcıda otomatik olarak `http://localhost:8501` adresinde açılır.

---

## 4. Ekran Görüntüleri

### Normal Çalışma Durumu (Sağlıklı Batarya — A+ / SoH %92.41)
![Normal Çalışma Durumu](screenshots/normal_calisma.png)

### Kritik Eşik Aşımı ve Alarm Anı (Garanti Sınırı Altı — D / SoH %64.02)
![Kritik Alarm Anı](screenshots/alarm_ani.png)
