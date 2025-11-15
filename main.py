# pip install selenium webdriver-manager beautifulsoup4 pandas

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import pandas as pd
import time

BASE = "https://idef.com.tr/katilimci-listesi?page={}"

def make_driver():
    opts = Options()
    opts.add_argument("--lang=tr-TR")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--start-maximized")
    # opts.add_argument("--headless=new")  # istersen arka planda
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)

def accept_cookies_if_any(driver, timeout=6):
    """Çerez/izin bandı varsa kapat."""
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "body"))
        )
        candidates = [
            "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÇĞİÖŞÜ', 'abcdefghijklmnopqrstuvxyzçğiöşü'), 'kabul')]",
            "//button[contains(., 'Kabul') or contains(., 'Accept') or contains(., 'Onayla') or contains(., 'Tamam')]",
            "//*[contains(@class,'cookie') and (self::button or self::a)]",
        ]
        for xp in candidates:
            els = driver.find_elements(By.XPATH, xp)
            if els:
                try:
                    els[0].click()
                    time.sleep(0.6)
                    break
                except:  # element detached vs.
                    pass
    except:
        pass

def smart_load(driver, expected=20, max_rounds=10, pause=0.8):
    """
    Aşağı kaydır, kart sayısını kontrol et; sayı artmayı bırakana
    veya 'expected' e ulaşana kadar tekrar et.
    """
    last_count = -1
    stable_rounds = 0
    for _ in range(max_rounds):
        # en alta kaydır
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(pause)

        # bir tık yukarı geri (bazı lazy-load'lar tetiklenir)
        driver.execute_script("window.scrollBy(0, -300);")
        time.sleep(0.2)

        # mevcut kart sayısı
        count = len(driver.find_elements(By.CSS_SELECTOR, 'a[href*="/katilimci/"] h2'))
        if count == last_count:
            stable_rounds += 1
        else:
            stable_rounds = 0
        last_count = count

        if count >= expected and stable_rounds >= 2:
            break
    return last_count

def parse_names_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    # birincil seçici
    names = [h2.get_text(strip=True) for h2 in soup.select('a[href*="/katilimci/"] h2') if h2.get_text(strip=True)]
    # yedek (olur da farklı tag kullanılmışsa)
    if not names:
        alt = soup.select("h2, h3")
        for t in alt:
            txt = t.get_text(strip=True)
            if txt and 2 <= len(txt) <= 120 and "katılımcı" not in txt.lower():
                names.append(txt)
    # tekrarları kaldır
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out

def normalize(text: str) -> str:
    text = (text or "").strip().upper()
    mapping = {
        "İ": "I", "İ": "I", "ı": "I",
        "Ş": "S", "ş": "S",
        "Ç": "C", "ç": "C",
        "Ü": "U", "ü": "U",
        "Ö": "O", "ö": "O",
        "Ğ": "G", "ğ": "G",
    }
    return "".join(mapping.get(ch, ch) for ch in text)

driver = make_driver()
all_names = []

try:
    first = True
    for page in range(1, 73):
        url = BASE.format(page)
        print(f"[{page}/72] {url}")
        driver.get(url)

        if first:
            accept_cookies_if_any(driver)
            first = False

        expected = 20 if page < 72 else 1

        # akıllı yükleme: sayı stabil olana ve hedefe ulaşana kadar kaydır/denetle
        count = smart_load(driver, expected=expected, max_rounds=12, pause=0.9)

        # son bir güvenlik beklemesi (DOM'a düşmesi için)
        try:
            WebDriverWait(driver, 6).until(
                lambda d: len(d.find_elements(By.CSS_SELECTOR, 'a[href*="/katilimci/"] h2')) >= min(expected, count)
            )
        except:
            pass

        names = parse_names_from_html(driver.page_source)

        # hâlâ 20'den azsa bir tur daha zorla
        if len(names) < expected and page < 72:
            time.sleep(1.2)
            count = smart_load(driver, expected=expected, max_rounds=6, pause=1.0)
            names = parse_names_from_html(driver.page_source)

        print(f"  -> {len(names)} firma bulundu")
        all_names.extend(names)
        time.sleep(0.4)

finally:
    driver.quit()

# benzersiz
all_names = list(dict.fromkeys(all_names))

# Türkçe uyumlu büyük harfe çevir
df = pd.DataFrame({"Firma": [normalize(n) for n in all_names]})

# CSV (Excel için BOM ile)
df.to_csv("firmalar.csv", index=False, encoding="utf-8-sig")

print(f"Toplam benzersiz firma: {len(all_names)}")
print("Kaydedildi: firmalar.csv")
