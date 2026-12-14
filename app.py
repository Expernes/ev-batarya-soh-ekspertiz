import datetime
import html
import os
import uuid
import fpdf
from fpdf import FPDF
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# 1. SAYFA YAPILANDIRMASI VE ÖZEL CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="EV Batarya SoH Ekspertiz & Değerleme",
    page_icon="🔋",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .karne-karti {
        padding: 20px;
        border-radius: 14px;
        color: white;
        text-align: center;
        box-shadow: 0 6px 18px rgba(0,0,0,0.15);
        margin-bottom: 16px;
    }
    .karne-not {
        font-size: 54px;
        font-weight: 800;
        line-height: 1.1;
        margin: 6px 0;
    }
    .karne-alt {
        font-size: 16px;
        opacity: 0.95;
    }
    .pasaport-kutu {
        background-color: #f8fafc;
        border-left: 5px solid #0ea5e9;
        padding: 14px 18px;
        border-radius: 8px;
        color: #0f172a;
        margin-bottom: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 1.5 HAZIR ARAÇ PROFİLLERİ (TÜRKİYE'DE EN YAYGIN 5 EV + MANUEL)
# ---------------------------------------------------------------------------
KIMYA_SECENEKLERI = [
    "NMC (Nikel Manganez Kobalt)",
    "LFP (Lityum Demir Fosfat)",
    "NCA (Nikel Kobalt Alüminyum)",
]

HAZIR_ARACLAR = {
    "Togg T10X V2 Uzun Menzil": {
        "marka_model": "Togg T10X V2 Uzun Menzil",
        "kimya": "NMC (Nikel Manganez Kobalt)",
        "kapasite_kwh": 88.5,
        "wltp": 523,
        "baz_fiyat": 1650000,
    },
    "Tesla Model Y RWD (Standart Menzil)": {
        "marka_model": "Tesla Model Y RWD",
        "kimya": "LFP (Lityum Demir Fosfat)",
        "kapasite_kwh": 60.0,
        "wltp": 455,
        "baz_fiyat": 1850000,
    },
    "BYD Atto 3 (Design)": {
        "marka_model": "BYD Atto 3 Design",
        "kimya": "LFP (Lityum Demir Fosfat)",
        "kapasite_kwh": 60.5,
        "wltp": 420,
        "baz_fiyat": 1500000,
    },
    "Renault Megane E-Tech EV60": {
        "marka_model": "Renault Megane E-Tech EV60",
        "kimya": "NMC (Nikel Manganez Kobalt)",
        "kapasite_kwh": 60.0,
        "wltp": 450,
        "baz_fiyat": 1450000,
    },
    "MG4 Electric (Luxury)": {
        "marka_model": "MG4 Electric Luxury",
        "kimya": "NMC (Nikel Manganez Kobalt)",
        "kapasite_kwh": 64.0,
        "wltp": 435,
        "baz_fiyat": 1250000,
    },
    "Manuel / Diğer Araç": None,
}


def profil_degisti():
    secim = st.session_state.secili_profil
    veri = HAZIR_ARACLAR.get(secim)
    if veri is not None:
        st.session_state.inp_marka_model = veri["marka_model"]
        st.session_state.inp_kimya = veri["kimya"]
        st.session_state.inp_kapasite = float(veri["kapasite_kwh"])
        st.session_state.inp_wltp = int(veri["wltp"])
        st.session_state.inp_baz_fiyat = int(veri["baz_fiyat"])


# ---------------------------------------------------------------------------
# 2. HESAPLAMA MOTORU (PROJE 5.3 + GEOTAB + GBA)
# ---------------------------------------------------------------------------
def soh_ve_degerleme_hesapla(
    yas: float,
    km: int,
    dc_orani: int,
    yuksek_guc_dc: bool,
    iklim: str,
    asiri_soc_bekleme: bool,
    kapasite_kwh: float,
    wltp_menzil_km: int,
    baz_fiyat_tl: float,
    kimya: str,
) -> dict:
    """
    Proje kılavuzu katsayıları:
      - Yıllık takvimsel yaşlanma: %1.2 / yıl
      - Döngüsel yaşlanma: her 20.000 km için %1.0
      - Sık DC şarj çarpanı: 1.3x
    Geotab referans eklentileri:
      - Sıcak iklim (>25°C >%35 gün): +0.4% / yıl
      - Aşırı SoC'da (%0/%100) uzun süre bekleme (>%80 süre): +0.3% / yıl
    """
    takvimsel_kayip = yas * 1.2
    dongusel_kayip = (km / 20000.0) * 1.0
    baz_kayip = takvimsel_kayip + dongusel_kayip

    if dc_orani < 12:
        dc_carpani = 1.00
        dc_sinifi = "Düşük DC Kullanımı (AC Ağırlıklı)"
    elif dc_orani < 40:
        dc_carpani = 1.15 if not yuksek_guc_dc else 1.22
        dc_sinifi = "Orta Düzey DC Kullanımı"
    else:
        dc_carpani = 1.30
        dc_sinifi = "Sık DC Hızlı Şarj (1.3x Stres)"

    dc_ek_kayip = baz_kayip * (dc_carpani - 1.0)
    yuksek_guc_ek = (yas * 0.25) if (yuksek_guc_dc and dc_orani >= 40) else 0.0

    iklim_katsayilari = {
        "Ilıman İklim (Yılın <%35'i >25°C)": 0.0,
        "Soğuk / Karasal İklim (Sık <0°C)": 0.2,
        "Sıcak İklim (Yılın >%35'i >25°C)": 0.4,
        "Aşırı Sıcak İklim (Sürekli >35°C)": 0.6,
    }
    iklim_ek_kayip = yas * iklim_katsayilari[iklim]
    soc_ek_kayip = (yas * 0.30) if asiri_soc_bekleme else 0.0

    toplam_kayip = (
        takvimsel_kayip
        + dongusel_kayip
        + dc_ek_kayip
        + yuksek_guc_ek
        + iklim_ek_kayip
        + soc_ek_kayip
    )
    soh = max(45.0, min(100.0, 100.0 - toplam_kayip))
    yillik_ort_kayip = (100.0 - soh) / yas if yas > 0 else 0.0

    kalan_kapasite = kapasite_kwh * (soh / 100.0)
    tahmini_menzil = int(round(wltp_menzil_km * (soh / 100.0)))
    tahmini_cevrim = int(round(km / max(wltp_menzil_km * 0.85, 1)))

    if soh >= 92:
        not_harf, durum, renk_hex, renk_rgb = "A+", "Mükemmel Batarya Sağlığı", "#10b981", (16, 185, 129)
        ikinci_omur = "Birincil EV Kullanımına Tam Uygun"
    elif soh >= 86:
        not_harf, durum, renk_hex, renk_rgb = "A", "Çok İyi / Sağlıklı", "#22c55e", (34, 197, 94)
        ikinci_omur = "Uzun Süreli EV Kullanımına Uygun"
    elif soh >= 80:
        not_harf, durum, renk_hex, renk_rgb = "B", "İyi / Normal Yaşlanma", "#3b82f6", (59, 130, 246)
        ikinci_omur = "Standart 2. El EV Kullanımına Uygun"
    elif soh >= 72:
        not_harf, durum, renk_hex, renk_rgb = "C", "Orta / Hızlanmış Yaşlanma", "#f59e0b", (245, 158, 11)
        ikinci_omur = "Şehir İçi EV / Yakın Vadede BESS (İkinci Ömür)"
    else:
        not_harf, durum, renk_hex, renk_rgb = "D", "Kritik / Garanti Eşiği Altı", "#ef4444", (239, 68, 68)
        ikinci_omur = "Modül Değişimi veya Sabit Depolama (BESS) Önerilir"

    batarya_deger_payi = baz_fiyat_tl * 0.35
    kapasite_deger_kaybi = batarya_deger_payi * ((100.0 - soh) / 100.0)

    if soh < 70:
        risk_iskonto_orani = 0.15
    elif soh < 80:
        risk_iskonto_orani = 0.05
    else:
        risk_iskonto_orani = 0.0

    risk_iskontosu_tl = baz_fiyat_tl * risk_iskonto_orani
    toplam_deger_kaybi_tl = kapasite_deger_kaybi + risk_iskontosu_tl
    deger_kaybi_yuzde = (toplam_deger_kaybi_tl / baz_fiyat_tl * 100.0) if baz_fiyat_tl > 0 else 0.0
    onerilen_fiyat_tl = max(0.0, baz_fiyat_tl - toplam_deger_kaybi_tl)

    geotab_beklenen_soh = max(50.0, 100.0 - (yas * 2.3))
    emsal_fark = soh - geotab_beklenen_soh

    oneriler = []
    if dc_orani >= 40:
        oneriler.append("Sık DC hızlı şarj alışkanlığı döngüsel yaşlanmayı 1.3x hızlandırmıştır; günlük kullanımda AC şarj önerilir.")
    else:
        oneriler.append("Dengeli AC/DC şarj profili batarya hücre kimyasını korumuştur.")
    if "Sıcak" in iklim:
        oneriler.append("Sıcak iklim geçmişi termal yaşlanmayı artırmaktadır; gölge park ve ön koşullandırma önemlidir.")
    if asiri_soc_bekleme:
        oneriler.append("Aracın %0 veya %100 dolulukta uzun süre beklemesi SEI tabakası büyümesini hızlandırmıştır (%20-%80 aralığı önerilir).")
    if soh < 75:
        oneriler.append("Satın alma öncesinde yetkili serviste OBD-II hücre voltaj dengesizliği (cell delta mV) testi yapılmalıdır.")
    else:
        oneriler.append(f"{kimya} batarya paketi mevcut SoH seviyesiyle 8 yıl / %70 üretici garanti sınırının üzerindedir.")

    return {
        "soh": round(soh, 2),
        "toplam_kayip": round(100.0 - soh, 2),
        "takvimsel_kayip": round(takvimsel_kayip, 2),
        "dongusel_kayip": round(dongusel_kayip, 2),
        "dc_ek_kayip": round(dc_ek_kayip + yuksek_guc_ek, 2),
        "iklim_ek_kayip": round(iklim_ek_kayip, 2),
        "soc_ek_kayip": round(soc_ek_kayip, 2),
        "dc_carpani": dc_carpani,
        "dc_sinifi": dc_sinifi,
        "yillik_ort_kayip": round(yillik_ort_kayip, 2),
        "kalan_kapasite": round(kalan_kapasite, 1),
        "tahmini_menzil": tahmini_menzil,
        "tahmini_cevrim": tahmini_cevrim,
        "not_harf": not_harf,
        "durum": durum,
        "renk_hex": renk_hex,
        "renk_rgb": renk_rgb,
        "ikinci_omur": ikinci_omur,
        "kapasite_deger_kaybi": round(kapasite_deger_kaybi, 0),
        "risk_iskontosu_tl": round(risk_iskontosu_tl, 0),
        "toplam_deger_kaybi_tl": round(toplam_deger_kaybi_tl, 0),
        "deger_kaybi_yuzde": round(deger_kaybi_yuzde, 2),
        "onerilen_fiyat_tl": round(onerilen_fiyat_tl, 0),
        "geotab_beklenen_soh": round(geotab_beklenen_soh, 2),
        "emsal_fark": round(emsal_fark, 2),
        "oneriler": oneriler,
    }


# ---------------------------------------------------------------------------
# 3. PLOTLY GRAFİKLERİ
# ---------------------------------------------------------------------------
def gauge_grafigi_olustur(soh: float, renk_hex: str) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=soh,
            number={"suffix": "%", "font": {"size": 44, "color": renk_hex}},
            delta={"reference": 80, "suffix": "% (80% Eşik)", "increasing": {"color": "#10b981"}, "decreasing": {"color": "#ef4444"}},
            title={"text": "Tahmini Batarya Sağlığı (SoH)", "font": {"size": 18}},
            gauge={
                "axis": {"range": [50, 100], "tickwidth": 1, "tickcolor": "#64748b"},
                "bar": {"color": renk_hex, "thickness": 0.28},
                "bgcolor": "white",
                "steps": [
                    {"range": [50, 70], "color": "#fee2e2"},
                    {"range": [70, 80], "color": "#fef3c7"},
                    {"range": [80, 90], "color": "#dbeafe"},
                    {"range": [90, 100], "color": "#d1fae5"},
                ],
                "threshold": {
                    "line": {"color": "#dc2626", "width": 4},
                    "thickness": 0.8,
                    "value": 70,
                },
            },
        )
    )
    fig.update_layout(height=300, margin=dict(l=20, r=20, t=50, b=10))
    return fig


def projeksiyon_grafigi_olustur(yas: float, sonuc: dict) -> go.Figure:
    yillar = list(range(0, 13))
    geotab_ort = [max(50, 100 - y * 2.3) for y in yillar]
    geotab_ac = [max(50, 100 - y * 1.5) for y in yillar]
    geotab_dc_yuksek = [max(50, 100 - y * 3.0) for y in yillar]

    arac_yillik_oran = sonuc["yillik_ort_kayip"] if yas > 0 else 1.8
    arac_egri = [max(45, 100 - y * arac_yillik_oran) for y in yillar]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=yillar, y=geotab_ac, mode="lines", name="Geotab İdeal AC (%1.5/yıl)", line=dict(color="#10b981", dash="dot")))
    fig.add_trace(go.Scatter(x=yillar, y=geotab_ort, mode="lines", name="Geotab Filo Ort. (%2.3/yıl)", line=dict(color="#64748b", dash="dash")))
    fig.add_trace(go.Scatter(x=yillar, y=geotab_dc_yuksek, mode="lines", name="Geotab Sık >100kW DC (%3.0/yıl)", line=dict(color="#f97316", dash="dot")))
    fig.add_trace(go.Scatter(x=yillar, y=arac_egri, mode="lines+markers", name="İncelenen Araç Projeksiyonu", line=dict(color=sonuc["renk_hex"], width=3.5)))

    fig.add_trace(
        go.Scatter(
            x=[yas],
            y=[sonuc["soh"]],
            mode="markers+text",
            name="Mevcut Durum",
            text=[f"%{sonuc['soh']}"],
            textposition="top right",
            marker=dict(size=14, color=sonuc["renk_hex"], line=dict(color="black", width=2)),
        )
    )
    fig.add_hline(y=70, line_dash="solid", line_color="#dc2626", annotation_text="Üretici Garanti Sınırı (%70)")

    fig.update_layout(
        title="Geotab Verileriyle 12 Yıllık SoH Karşılaştırması",
        xaxis_title="Araç Yaşı (Yıl)",
        yaxis_title="Batarya Sağlığı SoH (%)",
        yaxis=dict(range=[55, 102]),
        height=340,
        margin=dict(l=20, r=20, t=45, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=-0.32, xanchor="center", x=0.5),
    )
    return fig


def kirilim_grafigi_olustur(sonuc: dict) -> go.Figure:
    kategoriler = ["Takvimsel<br>(%1.2/yıl)", "Döngüsel<br>(%1/20bin km)", "DC Şarj<br>Stresi", "Sıcaklık /<br>İklim", "Aşırı SoC<br>Bekleme"]
    degerler = [
        sonuc["takvimsel_kayip"],
        sonuc["dongusel_kayip"],
        sonuc["dc_ek_kayip"],
        sonuc["iklim_ek_kayip"],
        sonuc["soc_ek_kayip"],
    ]
    renkler = ["#3b82f6", "#6366f1", "#f59e0b", "#ef4444", "#8b5cf6"]

    fig = go.Figure(
        go.Bar(
            x=kategoriler,
            y=degerler,
            marker_color=renkler,
            text=[f"-%{v:.2f}" for v in degerler],
            textposition="outside",
        )
    )
    fig.update_layout(
        title="Kapasite Kaybı Faktör Dağılımı (%)",
        yaxis_title="Kayıp Oranı (%)",
        height=300,
        margin=dict(l=20, r=20, t=45, b=20),
        yaxis=dict(range=[0, max(degerler + [1]) * 1.25]),
    )
    return fig


# ---------------------------------------------------------------------------
# 4. TEK SAYFALIK YAZDIRILABİLİR HTML EKSPERTİZ RAPORU
# ---------------------------------------------------------------------------
def html_rapor_olustur(arac: dict, sonuc: dict) -> str:
    tarih = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    oneriler_li = "".join(f"<li>{html.escape(o)}</li>" for o in sonuc["oneriler"])

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<title>EV Batarya Ekspertiz Karnesi - {html.escape(arac['plaka'])}</title>
<style>
  @page {{ size: A4; margin: 10mm; }}
  * {{ box-sizing: border-box; font-family: 'Segoe UI', Arial, sans-serif; }}
  body {{ margin: 0; padding: 14px; background: #fff; color: #0f172a; font-size: 12px; }}
  .header {{
      background: linear-gradient(135deg, #0f172a, #1e293b);
      color: #fff; padding: 16px 20px; border-radius: 10px;
      display: flex; justify-content: space-between; align-items: center;
  }}
  .header h1 {{ margin: 0; font-size: 18px; letter-spacing: 0.4px; }}
  .header p {{ margin: 3px 0 0; font-size: 11px; color: #cbd5e1; }}
  .badge {{
      background: {sonuc['renk_hex']}; color: #fff; padding: 10px 18px;
      border-radius: 10px; text-align: center; min-width: 130px;
  }}
  .badge .grade {{ font-size: 28px; font-weight: 800; line-height: 1; }}
  .badge .soh {{ font-size: 14px; font-weight: 600; margin-top: 3px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }}
  .card {{
      border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px;
      background: #f8fafc;
  }}
  .card h3 {{
      margin: 0 0 8px; font-size: 13px; color: #0f172a;
      border-bottom: 2px solid {sonuc['renk_hex']}; padding-bottom: 4px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11.5px; }}
  td {{ padding: 4px 2px; border-bottom: 1px solid #e2e8f0; }}
  td:last-child {{ text-align: right; font-weight: 600; }}
  .bar-bg {{ background: #e2e8f0; height: 10px; border-radius: 5px; overflow: hidden; margin: 6px 0; }}
  .bar-fill {{ background: {sonuc['renk_hex']}; height: 100%; width: {sonuc['soh']}%; }}
  .val-box {{
      margin-top: 12px; border: 2px solid {sonuc['renk_hex']}; border-radius: 8px;
      padding: 12px; display: flex; justify-content: space-between; background: #fff;
  }}
  .val-item {{ text-align: center; flex: 1; }}
  .val-item span {{ display: block; font-size: 10.5px; color: #475569; }}
  .val-item strong {{ font-size: 16px; color: #0f172a; }}
  .notes {{ margin-top: 12px; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 14px; }}
  .notes ul {{ margin: 6px 0 0; padding-left: 18px; }}
  .notes li {{ margin-bottom: 4px; }}
  .footer {{
      margin-top: 14px; padding-top: 8px; border-top: 1px dashed #94a3b8;
      display: flex; justify-content: space-between; font-size: 10px; color: #475569;
  }}
  @media print {{
      body {{ padding: 0; }}
      .no-print {{ display: none; }}
  }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1>İKİNCİ EL EV BATARYA SAĞLIK (SoH) VE DEĞERLEME KARNESİ</h1>
      <p>GAKMYO HEMTT | Geotab Batarya Yaşlanma Modeli & GBA Batarya Pasaportu Uyumlu</p>
      <p>Rapor Tarihi: {tarih} | Pasaport UUID: {arac['uuid']}</p>
    </div>
    <div class="badge">
      <div class="grade">{sonuc['not_harf']}</div>
      <div class="soh">SoH: %{sonuc['soh']}</div>
    </div>
  </div>

  <div class="card" style="margin-top:12px;">
    <strong>Batarya Durum Özeti:</strong> {html.escape(sonuc['durum'])} — Geotab filo ortalamasına göre fark:
    <strong>{sonuc['emsal_fark']:+.2f}%</strong> (Emsal Beklenen: %{sonuc['geotab_beklenen_soh']})
    <div class="bar-bg"><div class="bar-fill"></div></div>
  </div>

  <div class="grid">
    <div class="card">
      <h3>Araç & GBA Batarya Pasaportu Bilgileri</h3>
      <table>
        <tr><td>Marka / Model</td><td>{html.escape(arac['marka_model'])}</td></tr>
        <tr><td>Plaka / Şasi (VIN)</td><td>{html.escape(arac['plaka'])}</td></tr>
        <tr><td>Araç Yaşı / Kilometre</td><td>{arac['yas']} Yıl / {arac['km']:,} km</td></tr>
        <tr><td>Batarya Kimyası</td><td>{html.escape(arac['kimya'])}</td></tr>
        <tr><td>Nominal / Kalan Kapasite</td><td>{arac['kapasite_kwh']} kWh / {sonuc['kalan_kapasite']} kWh</td></tr>
        <tr><td>WLTP / Tahmini Güncel Menzil</td><td>{arac['wltp']} km / {sonuc['tahmini_menzil']} km</td></tr>
        <tr><td>Tahmini Tam Çevrim (Cycle)</td><td>~{sonuc['tahmini_cevrim']} çevrim</td></tr>
        <tr><td>İkinci Ömür (Second-Life)</td><td>{html.escape(sonuc['ikinci_omur'])}</td></tr>
      </table>
    </div>

    <div class="card">
      <h3>Degradasyon (Yaşlanma) Kırılımı</h3>
      <table>
        <tr><td>Takvimsel Yaşlanma (%1.2/yıl)</td><td>-%{sonuc['takvimsel_kayip']}</td></tr>
        <tr><td>Döngüsel Yaşlanma (%1/20.000 km)</td><td>-%{sonuc['dongusel_kayip']}</td></tr>
        <tr><td>DC Şarj Oranı / Çarpan</td><td>%{arac['dc_orani']} ({sonuc['dc_carpani']}x)</td></tr>
        <tr><td>DC Şarj Ek Stres Kaybı</td><td>-%{sonuc['dc_ek_kayip']}</td></tr>
        <tr><td>Sıcaklık Geçmişi Etkisi</td><td>-%{sonuc['iklim_ek_kayip']}</td></tr>
        <tr><td>Aşırı SoC (%0/%100) Bekleme</td><td>-%{sonuc['soc_ek_kayip']}</td></tr>
        <tr><td>Yıllık Ortalama Yaşlanma</td><td>%{sonuc['yillik_ort_kayip']} / yıl</td></tr>
        <tr><td><strong>Toplam Kapasite Kaybı</strong></td><td><strong>-%{sonuc['toplam_kayip']}</strong></td></tr>
      </table>
    </div>
  </div>

  <div class="val-box">
    <div class="val-item">
      <span>2. El Piyasa Baz Fiyatı</span>
      <strong>{arac['baz_fiyat']:,.0f} TL</strong>
    </div>
    <div class="val-item">
      <span>Batarya Kaynaklı Değer Kaybı</span>
      <strong style="color:#dc2626;">-{sonuc['toplam_deger_kaybi_tl']:,.0f} TL (%{sonuc['deger_kaybi_yuzde']})</strong>
    </div>
    <div class="val-item">
      <span>Önerilen Ekspertiz Alım Değeri</span>
      <strong style="color:{sonuc['renk_hex']};">{sonuc['onerilen_fiyat_tl']:,.0f} TL</strong>
    </div>
  </div>

  <div class="notes">
    <strong>Ekspertiz Teknik Değerlendirme ve Öneriler:</strong>
    <ul>{oneriler_li}</ul>
  </div>

  <div class="footer">
    <span>Kaynak: Geotab EV Battery Degradation Study & Global Battery Alliance (EU 2023/1542)</span>
    <span>Bu belge istatistiksel tahmin raporudur; kesin ölçüm için BMS/OBD-II testi önerilir.</span>
  </div>

  <div class="no-print" style="text-align:center; margin-top:16px;">
    <button onclick="window.print()" style="padding:10px 22px; background:#0f172a; color:#fff; border:none; border-radius:6px; cursor:pointer; font-weight:600;">
      Tek Sayfa Olarak Yazdır / PDF Kaydet
    </button>
  </div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# 5. TEK SAYFALIK RENKLİ PDF EKSPERTİZ RAPORU (FPDF)
# ---------------------------------------------------------------------------
def _tr_temizle(metin: str) -> str:
    cevir = str.maketrans("çÇğĞıİöÖşŞüÜ", "cCgGiIoOsSuU")
    return metin.translate(cevir)


def pdf_rapor_olustur(arac: dict, sonuc: dict) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    font_adaylari = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ]
    font_adi = "Helvetica"
    turkce_font_var = False
    fpdf_major = int(getattr(fpdf, "__version__", "1").split(".")[0])

    for reg_yol, bold_yol in font_adaylari:
        if os.path.exists(reg_yol) and os.path.exists(bold_yol):
            try:
                if fpdf_major >= 2:
                    pdf.add_font("TRFont", "", reg_yol)
                    pdf.add_font("TRFont", "B", bold_yol)
                else:
                    pdf.add_font("TRFont", "", reg_yol, uni=True)
                    pdf.add_font("TRFont", "B", bold_yol, uni=True)
                font_adi = "TRFont"
                turkce_font_var = True
                break
            except Exception:
                continue

    def t(metin: str) -> str:
        return str(metin) if turkce_font_var else _tr_temizle(str(metin))

    r, g, b = sonuc["renk_rgb"]
    tarih = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")

    # ÜST BANNER
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(10, 10, 190, 28, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(15, 14)
    pdf.set_font(font_adi, "B", 13)
    pdf.cell(135, 7, t("İKİNCİ EL EV BATARYA SAĞLIK (SoH) EKSPERTİZ KARNESİ"))
    pdf.set_xy(15, 22)
    pdf.set_font(font_adi, "", 8.5)
    pdf.cell(135, 5, t("GAKMYO HEMTT | Geotab Yaşlanma Verisi & GBA Batarya Pasaportu"))
    pdf.set_xy(15, 28)
    pdf.cell(135, 5, t(f"Tarih: {tarih}   |   Pasaport ID: {arac['uuid']}"))

    # RENKLİ NOT ROZETİ
    pdf.set_fill_color(r, g, b)
    pdf.rect(156, 13, 40, 22, "F")
    pdf.set_xy(156, 15)
    pdf.set_font(font_adi, "B", 18)
    pdf.cell(40, 10, t(sonuc["not_harf"]), align="C")
    pdf.set_xy(156, 26)
    pdf.set_font(font_adi, "B", 10)
    pdf.cell(40, 6, t(f"SoH: %{sonuc['soh']}"), align="C")

    # SAĞLIK ÇUBUĞU KUTUSU
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(10, 42, 190, 18, "DF")
    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(14, 44)
    pdf.set_font(font_adi, "B", 9.5)
    pdf.cell(180, 6, t(f"Durum: {sonuc['durum']}   |   Geotab Emsal Farkı: {sonuc['emsal_fark']:+.2f}%"))
    pdf.set_fill_color(226, 232, 240)
    pdf.rect(14, 52, 182, 5, "F")
    pdf.set_fill_color(r, g, b)
    pdf.rect(14, 52, 182 * (sonuc["soh"] / 100.0), 5, "F")

    # İKİ SÜTUNLU BİLGİ KUTULARI
    y_start = 65
    pdf.set_fill_color(248, 250, 252)
    pdf.rect(10, y_start, 92, 82, "DF")
    pdf.set_fill_color(r, g, b)
    pdf.rect(10, y_start, 92, 7, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(12, y_start + 1)
    pdf.set_font(font_adi, "B", 9)
    pdf.cell(88, 5, t("ARAÇ & GBA BATARYA PASAPORTU"))

    sol_satirlar = [
        ("Marka / Model", arac["marka_model"]),
        ("Plaka / Şasi", arac["plaka"]),
        ("Yaş / Kilometre", f"{arac['yas']} Yıl / {arac['km']:,} km"),
        ("Batarya Kimyası", arac["kimya"]),
        ("Nominal Kapasite", f"{arac['kapasite_kwh']} kWh"),
        ("Kalan Kapasite", f"{sonuc['kalan_kapasite']} kWh"),
        ("Güncel Menzil", f"{sonuc['tahmini_menzil']} km (WLTP {arac['wltp']})"),
        ("Tahmini Çevrim", f"~{sonuc['tahmini_cevrim']} tam çevrim"),
        ("2. Ömür Durumu", sonuc["ikinci_omur"][:28]),
    ]
    pdf.set_text_color(15, 23, 42)
    y_cursor = y_start + 10
    for etiket, deger in sol_satirlar:
        pdf.set_xy(12, y_cursor)
        pdf.set_font(font_adi, "", 8.2)
        pdf.cell(36, 7.5, t(etiket))
        pdf.set_font(font_adi, "B", 8.2)
        pdf.cell(52, 7.5, t(deger), align="R")
        y_cursor += 7.8

    pdf.set_fill_color(248, 250, 252)
    pdf.rect(108, y_start, 92, 82, "DF")
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(108, y_start, 92, 7, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(110, y_start + 1)
    pdf.set_font(font_adi, "B", 9)
    pdf.cell(88, 5, t("DEGRADASYON ANALİZİ (GEOTAB)"))

    sag_satirlar = [
        ("Takvimsel (%1.2/yıl)", f"-%{sonuc['takvimsel_kayip']}"),
        ("Döngüsel (%1/20bin km)", f"-%{sonuc['dongusel_kayip']}"),
        ("DC Şarj Oranı / Çarpan", f"%{arac['dc_orani']} ({sonuc['dc_carpani']}x)"),
        ("DC Şarj Ek Stresi", f"-%{sonuc['dc_ek_kayip']}"),
        ("Sıcaklık / İklim Etkisi", f"-%{sonuc['iklim_ek_kayip']}"),
        ("Aşırı SoC Bekleme", f"-%{sonuc['soc_ek_kayip']}"),
        ("Yıllık Ort. Kayıp", f"%{sonuc['yillik_ort_kayip']} / yıl"),
        ("Geotab Emsal SoH", f"%{sonuc['geotab_beklenen_soh']}"),
        ("TOPLAM KAYIP", f"-%{sonuc['toplam_kayip']}"),
    ]
    pdf.set_text_color(15, 23, 42)
    y_cursor = y_start + 10
    for etiket, deger in sag_satirlar:
        pdf.set_xy(110, y_cursor)
        pdf.set_font(font_adi, "B" if etiket == "TOPLAM KAYIP" else "", 8.2)
        pdf.cell(46, 7.5, t(etiket))
        pdf.set_font(font_adi, "B", 8.2)
        pdf.cell(42, 7.5, t(deger), align="R")
        y_cursor += 7.8

    # İKİNCİ EL DEĞERLEME KUTUSU
    y_val = 153
    pdf.set_draw_color(r, g, b)
    pdf.set_line_width(0.8)
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(10, y_val, 190, 32, "DF")
    pdf.set_line_width(0.2)

    pdf.set_xy(14, y_val + 3)
    pdf.set_font(font_adi, "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(180, 6, t("İKİNCİ EL BATARYA DEĞERLEME ÖZETİ"))

    sutunlar = [
        ("Piyasa Baz Fiyatı", f"{arac['baz_fiyat']:,.0f} TL", (15, 23, 42)),
        (f"Tahmini Değer Kaybı (%{sonuc['deger_kaybi_yuzde']})", f"-{sonuc['toplam_deger_kaybi_tl']:,.0f} TL", (220, 38, 38)),
        ("Önerilen Alım Fiyatı", f"{sonuc['onerilen_fiyat_tl']:,.0f} TL", (r, g, b)),
    ]
    for idx, (baslik, tutar, renk) in enumerate(sutunlar):
        x_pos = 14 + idx * 62
        pdf.set_xy(x_pos, y_val + 11)
        pdf.set_text_color(71, 85, 105)
        pdf.set_font(font_adi, "", 8.2)
        pdf.cell(58, 5, t(baslik), align="C")
        pdf.set_xy(x_pos, y_val + 18)
        pdf.set_text_color(*renk)
        pdf.set_font(font_adi, "B", 12)
        pdf.cell(58, 8, t(tutar), align="C")

    # EKSPERTİZ TEKNİK NOTLARI
    y_not = 191
    pdf.set_draw_color(203, 213, 225)
    pdf.set_fill_color(248, 250, 252)
    pdf.rect(10, y_not, 190, 58, "DF")
    pdf.set_xy(14, y_not + 3)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font(font_adi, "B", 9.5)
    pdf.cell(180, 6, t("EKSPERTİZ DEĞERLENDİRME VE TEKNİK ÖNERİLER"))

    pdf.set_font(font_adi, "", 8.5)
    y_line = y_not + 11
    for oneri in sonuc["oneriler"]:
        pdf.set_xy(14, y_line)
        pdf.multi_cell(182, 5, t(f"- {oneri}"))
        y_line = pdf.get_y() + 1.5

    # İMZA / ONAY VE ALT BİLGİ
    pdf.set_draw_color(148, 163, 184)
    pdf.line(10, 258, 200, 258)
    pdf.set_text_color(71, 85, 105)
    pdf.set_font(font_adi, "", 8)
    pdf.set_xy(12, 261)
    pdf.cell(90, 5, t("Ekspertiz Uzmanı / Onay: _______________________"))
    pdf.set_xy(110, 261)
    pdf.cell(88, 5, t("Alıcı / Satıcı Bilgi Onayı: _______________________"), align="R")

    pdf.set_xy(10, 274)
    pdf.set_font(font_adi, "", 7.5)
    pdf.multi_cell(
        190,
        4,
        t(
            "Kaynak: Geotab EV Battery Health Study (22.700 araç telemetri verisi) & Global Battery Alliance (GBA) "
            "Batarya Pasaportu (AB 2023/1542). Bu rapor istatistiksel tahmin niteliğindedir; kesin hukuki ekspertiz "
            "için BMS / OBD-II tam deşarj kapasite testi gereklidir."
        ),
        align="C",
    )

    try:
        cikti = pdf.output()
        if isinstance(cikti, (bytes, bytearray)):
            return bytes(cikti)
        cikti = pdf.output(dest="S")
        return cikti.encode("latin-1") if isinstance(cikti, str) else bytes(cikti)
    except Exception:
        cikti = pdf.output(dest="S")
        return cikti.encode("latin-1") if isinstance(cikti, str) else bytes(cikti)


# ---------------------------------------------------------------------------
# 6. STREAMLIT ARAYÜZÜ
# ---------------------------------------------------------------------------
st.title("🔋 İkinci El EV Batarya Sağlık Skoru (SoH) ve Değerleme Formu")
st.caption(
    "Geotab EV Battery Degradation Study ve Global Battery Alliance (GBA) Batarya Pasaportu standartlarına dayalı "
    "2. el ekspertiz tahmin ve karne aracı."
)

if "pasaport_uuid" not in st.session_state:
    st.session_state.pasaport_uuid = f"GBA-{str(uuid.uuid4())[:8].upper()}"

# İlk açılışta varsayılan profil değerlerini yükle
if "secili_profil" not in st.session_state:
    ilk_profil = "Togg T10X V2 Uzun Menzil"
    st.session_state.secili_profil = ilk_profil
    st.session_state.inp_marka_model = HAZIR_ARACLAR[ilk_profil]["marka_model"]
    st.session_state.inp_kimya = HAZIR_ARACLAR[ilk_profil]["kimya"]
    st.session_state.inp_kapasite = float(HAZIR_ARACLAR[ilk_profil]["kapasite_kwh"])
    st.session_state.inp_wltp = int(HAZIR_ARACLAR[ilk_profil]["wltp"])
    st.session_state.inp_baz_fiyat = int(HAZIR_ARACLAR[ilk_profil]["baz_fiyat"])

with st.sidebar:
    st.header("🚗 Araç ve Kullanım Verileri")

    st.selectbox(
        "Hazır Araç Profili (Otomatik Doldur)",
        options=list(HAZIR_ARACLAR.keys()),
        key="secili_profil",
        on_change=profil_degisti,
    )
    if st.session_state.secili_profil == "Manuel / Diğer Araç":
        st.caption("✏️ Manuel mod: Aşağıdaki tüm teknik verileri elle girebilirsiniz.")
    else:
        st.caption("ℹ️ Fabrika verileri otomatik dolduruldu; isterseniz değerleri düzenleyebilirsiniz.")

    marka_model = st.text_input("Marka / Model", key="inp_marka_model")
    plaka = st.text_input("Plaka veya Şasi No (VIN)", value="16 EV 2026")
    kimya = st.selectbox("Batarya Kimyası (GBA)", KIMYA_SECENEKLERI, key="inp_kimya")

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        kapasite_kwh = st.number_input("Batarya (kWh)", min_value=20.0, max_value=150.0, step=0.5, key="inp_kapasite")
    with col_s2:
        wltp = st.number_input("WLTP Menzil (km)", min_value=150, max_value=900, step=10, key="inp_wltp")

    baz_fiyat = st.number_input("Emsal 2. El Piyasa Fiyatı (TL)", min_value=300000, max_value=15000000, step=25000, key="inp_baz_fiyat")

    st.divider()
    st.subheader("⚡ Yaşlanma ve Şarj Alışkanlıkları")

    yas = st.slider("Araç Yaşı (Yıl)", min_value=0.5, max_value=12.0, value=3.0, step=0.5)
    km = st.slider("Araç Kilometresi (km)", min_value=0, max_value=300000, value=60000, step=5000)
    dc_orani = st.slider("DC Hızlı Şarj Oranı (%)", min_value=0, max_value=100, value=25, step=5)
    yuksek_guc_dc = st.checkbox("Sık >100 kW Ultra Hızlı DC Şarj Kullanımı", value=False)
    iklim = st.selectbox(
        "Sıcaklık / İklim Geçmişi",
        [
            "Ilıman İklim (Yılın <%35'i >25°C)",
            "Soğuk / Karasal İklim (Sık <0°C)",
            "Sıcak İklim (Yılın >%35'i >25°C)",
            "Aşırı Sıcak İklim (Sürekli >35°C)",
        ],
    )
    asiri_soc_bekleme = st.checkbox("Sık %100 veya %0 Şarjda Uzun Süre Park Etme", value=False)

sonuc = soh_ve_degerleme_hesapla(
    yas=yas,
    km=km,
    dc_orani=dc_orani,
    yuksek_guc_dc=yuksek_guc_dc,
    iklim=iklim,
    asiri_soc_bekleme=asiri_soc_bekleme,
    kapasite_kwh=kapasite_kwh,
    wltp_menzil_km=wltp,
    baz_fiyat_tl=baz_fiyat,
    kimya=kimya,
)

arac_bilgi = {
    "marka_model": marka_model or "Belirtilmedi",
    "plaka": plaka or "Belirtilmedi",
    "kimya": kimya,
    "kapasite_kwh": kapasite_kwh,
    "wltp": wltp,
    "baz_fiyat": baz_fiyat,
    "yas": yas,
    "km": km,
    "dc_orani": dc_orani,
    "uuid": st.session_state.pasaport_uuid,
}

col_karne, col_gauge = st.columns([1.05, 1.35])

with col_karne:
    st.markdown(
        f"""
        <div class="karne-karti" style="background: linear-gradient(135deg, {sonuc['renk_hex']}, #0f172a);">
            <div style="font-size:14px; letter-spacing:1px; text-transform:uppercase;">EKSPERTİZ BATARYA NOTU</div>
            <div class="karne-not">{sonuc['not_harf']}</div>
            <div class="karne-alt"><strong>SoH: %{sonuc['soh']}</strong> — {sonuc['durum']}</div>
            <div style="margin-top:8px; font-size:13px; opacity:0.9;">
                {sonuc['dc_sinifi']} | Çarpan: {sonuc['dc_carpani']}x
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Kalan Kapasite", f"{sonuc['kalan_kapasite']} kWh", f"-{kapasite_kwh - sonuc['kalan_kapasite']:.1f} kWh")
    m2.metric("Tahmini Menzil", f"{sonuc['tahmini_menzil']} km", f"-{wltp - sonuc['tahmini_menzil']} km")
    m3.metric("Geotab Emsal Farkı", f"{sonuc['emsal_fark']:+.2f}%", f"Ort: %{sonuc['geotab_beklenen_soh']}")

with col_gauge:
    st.plotly_chart(gauge_grafigi_olustur(sonuc["soh"], sonuc["renk_hex"]), use_container_width=True)

st.subheader("💰 İkinci El Batarya Değerleme Özeti")
v1, v2, v3, v4 = st.columns(4)
v1.metric("Piyasa Baz Fiyatı", f"{baz_fiyat:,.0f} TL")
v2.metric("Kapasite Değer Kaybı", f"-{sonuc['kapasite_deger_kaybi']:,.0f} TL")
v3.metric("Eşik Risk İskontosu", f"-{sonuc['risk_iskontosu_tl']:,.0f} TL")
v4.metric("Önerilen Alım Fiyatı", f"{sonuc['onerilen_fiyat_tl']:,.0f} TL", f"-{sonuc['deger_kaybi_yuzde']}%")

st.divider()
g1, g2 = st.columns([1.3, 1.0])
with g1:
    st.plotly_chart(projeksiyon_grafigi_olustur(yas, sonuc), use_container_width=True)
with g2:
    st.plotly_chart(kirilim_grafigi_olustur(sonuc), use_container_width=True)

st.divider()
p_col, n_col = st.columns(2)

with p_col:
    st.subheader("🛂 GBA Batarya Pasaportu Özeti (AB 2023/1542)")
    st.markdown(
        f"""
        <div class="pasaport-kutu">
            <strong>Pasaport UUID:</strong> {arac_bilgi['uuid']}<br>
            <strong>Kimya & Nominal Kapasite:</strong> {kimya} / {kapasite_kwh} kWh<br>
            <strong>Tahmini Tam Çevrim Sayısı:</strong> ~{sonuc['tahmini_cevrim']} çevrim<br>
            <strong>Yıllık Ortalama Degradasyon:</strong> %{sonuc['yillik_ort_kayip']} / yıl<br>
            <strong>İkinci Ömür (Second-Life) Uygunluğu:</strong> {sonuc['ikinci_omur']}
        </div>
        """,
        unsafe_allow_html=True,
    )

with n_col:
    st.subheader("📋 Ekspertiz Değerlendirme Notları")
    for o in sonuc["oneriler"]:
        st.info(o)

st.divider()
st.subheader("🖨️ Tek Sayfalık Yazdırılabilir Ekspertiz Raporu")

html_icerik = html_rapor_olustur(arac_bilgi, sonuc)
pdf_icerik = pdf_rapor_olustur(arac_bilgi, sonuc)
dosya_adi = f"EV_Ekspertiz_{(plaka or 'Arac').replace(' ', '_')}"

b1, b2 = st.columns(2)
with b1:
    st.download_button(
        label="📄 Tek Sayfa PDF Ekspertiz Karnesi İndir",
        data=pdf_icerik,
        file_name=f"{dosya_adi}.pdf",
        mime="application/pdf",
        use_container_width=True,
        type="primary",
    )
with b2:
    st.download_button(
        label="🌐 Yazdırılabilir HTML Ekspertiz Karnesi İndir",
        data=html_icerik.encode("utf-8"),
        file_name=f"{dosya_adi}.html",
        mime="text/html",
        use_container_width=True,
    )

with st.expander("🔍 HTML Ekspertiz Karnesi Canlı Önizleme"):
    st.components.v1.html(html_icerik, height=720, scrolling=True)
