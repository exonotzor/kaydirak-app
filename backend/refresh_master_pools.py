"""
Kaydırak - 2 Günlük (48 Saatlik) Ana Havuz (1.330 Ürün) Otomatik Tazeleme Motoru
Her 48 saatte bir Amazon TR, Hepsiburada ve Idefix'in 32 alt kategorisindeki Çok Satanlar
listelerini tarar, güncel mağaza fiyatlarını (Idefix thirtyDaysLowPrice dahil) çeker,
tüm görselleri HTTP 200 ile doğrular ve backend/pool/*.json dosyalarını günceller.
"""

import json
import os
import re
import sys
import time
import urllib3
import requests as std_requests
from curl_cffi import requests as cffi_requests
from bs4 import BeautifulSoup

from backend.build_bestseller_pools import (
    SUBCATEGORIES,
    clean_title,
    is_valid_for_category,
    compute_prices,
    parse_tr_price,
    verify_pool_images,
    harvest_hepsiburada,
)

IDEFIX_SUBCATEGORIES = {
    'Teknoloji': [
        ('Projeksiyon & Ev Sineması', ['/projeksiyon-cihazi-c-231433022', '/tv-goruntu-ses-c-2314']),
        ('Oyun & Konsol', ['/oyun-konsollari-c-2308', '/konsol-aksesuarlari-c-2308758120', '/pc-joystick-gamepad-aksesuarlari-c-230865728']),
        ('Bilgisayar & Tablet', ['/bilgisayar-ve-tablet-c-2302', '/tablet-c-230262739']),
        ('Monitör & Ekran', ['/monitorler-c-230255517']),
        ('Mekanik Klavye', ['/gaming-klavye-c-230835467', '/klavye-c-230239773']),
        ('Kulaklık & Ses', ['/gaming-kulaklik-c-230890672', '/kulaklik-c-231444006']),
        ('Veri Depolama & SSD', ['/veri-depolama-c-230291722', '/tasinabilir-diskler-c-230270068']),
        ('Fotoğraf & Video', ['/foto-kamera-c-2307', '/aksiyon-kameralari-c-230764507']),
        ('Ağ & Powerbank', ['/ag-modem-c-230213904', '/powerbank-c-230159283']),
        ('Ofis & Elektronik', ['/yazicilar-c-230286380', '/teknoloji-c-23']),
        ('Mouse & Akıllı Saat & Ses', ['/gaming-mouse-c-230861751', '/akilli-saatler-smartwatch-c-230993929'])
    ],
    'Moda': [
        ('Erkek Üst Giyim', ['/erkek-giyim-c-5507240150']),
        ('Kadın Giyim', ['/kadin-elbise-c-550916706', '/kadin-gomlek-ve-bluzlar-l-13257']),
        ('Dış Giyim', ['/kadin-ceket-c-5509692200', '/kadin-hirka-c-550910384', '/kadin-sweatshirt-c-550952755']),
        ('Jean & Pantolon', ['/kadin-jean-c-550963769', '/kadin-pantolon-c-550976511']),
        ('Çanta & Valiz', ['/cantalar-valizler-c-5511']),
        ('Saat & Gözlük', ['/saat-c-5501500910', '/gozlukler-c-5508']),
        ('Takı & Aksesuar', ['/taki-ve-mucevher-c-5506', '/kemer-c-550463738']),
        ('Ev Giyimi & Pijama', ['/pijama-c-550931120', '/ev-giyim-c-5509']),
        ('Spor & Aktif Giyim', ['/spor-giyim-c-7704']),
        ('Ayakkabı & Sneaker', ['/sneaker-c-550342261', '/gunluk-ayakkabi-c-550327518'])
    ],
    'Ev & Yaşam': [
        ('Küçük Ev Aletleri', ['/gida-hazirlama-c-2311970490', '/icecek-hazirlama-c-2311382370']),
        ('Pişirme & Tencere', ['/gida-pisirme-c-2311348910', '/sofra-mutfak-c-2206']),
        ('Sofra & Sunum', ['/yemek-takimlari-c-220624792', '/ev-gerecleri-c-2203']),
        ('Ev Tekstili', ['/ev-tekstili-c-2204']),
        ('Ütü & Süpürge', ['/utuler-c-2311258000', '/dikey-supurge-c-231175430', '/robot-supurge-c-2311110060']),
        ('Aydınlatma & Dekor', ['/aydinlatma-c-2201', '/ev-dekorasyon-c-2202']),
        ('Tamir & Hırdavat', ['/elektrikli-el-aletleri-c-5303500630', '/hirdavat-c-53']),
        ('Kamp & Outdoor', ['/kamp-sandalyesi-c-770573348', '/kamp-malzemeleri-c-7705']),
        ('Spor & Ev Fitness', ['/fitness-kondisyon-c-7701']),
        ('Kutu Oyunu & Hobi', ['/kutu-oyunlari-c-660110680', '/puzzle-c-660140748']),
        ('Kahve & Termos', ['/kahve-hazirlama-c-2311805100', '/termos-mataralar-c-770532183'])
    ],
    'Kozmetik': [
        ('Parfüm & Deodorant', ['/parfum-ve-deodorant-c-4403992550', '/roll-on-ve-stick-c-440322972']),
        ('Cilt Serumu & Asit', ['/cilt-bakim-c-4403999870']),
        ('Kore Kozmetik & Tonik', ['/kore-kozmetik-l-42012']),
        ('Yüz Bakımı & Maske', ['/bb-kremler-c-440367703', '/kapatici-c-440344466']),
        ('Güneş Bakımı', ['/gunes-urunleri-c-4403980570']),
        ('Saç Bakımı', ['/sampuanlar-c-440243234', '/sac-maskeleri-bakim-krem-losyon-ve-spreyleri-c-440226781']),
        ('Makyaj & Göz', ['/maskara-c-440319818', '/fondoten-c-440312986']),
        ('Dudak & Tırnak', ['/rujlar-c-440344872', '/oje-ve-tirnak-bakim-c-4403']),
        ('Kişisel Bakım Cihazı', ['/elektrikli-kisisel-bakim-aletleri-c-2316', '/sac-kurutma-makineleri-c-2316702316']),
        ('Ağız & Diş Bakımı', ['/agiz-bakim-c-4402630750']),
        ('Vücut & Aromaterapi', ['/kisisel-bakim-c-4402'])
    ]
}

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

urllib3.disable_warnings()


def harvest_amazon_with_warmup(per_subcat=32):
    print(f"\n=== [POOL REFRESH] HARVESTING AMAZON TR (32 Sub-Categories, target {per_subcat}/subcat) ===")
    pool = {cat: [] for cat in SUBCATEGORIES}
    seen_asins = set()
    seen_titles = set()
    session = cffi_requests.Session()
    headers = {
        'Accept-Language': 'tr-TR,tr;q=0.9',
        'Referer': 'https://www.amazon.com.tr/',
    }
    try:
        session.get(
            'https://www.amazon.com.tr/',
            impersonate='chrome120',
            headers=headers,
            timeout=10,
            verify=False,
        )
    except Exception:
        pass

    for cat, subcats in SUBCATEGORIES.items():
        target_for_cat = 18 if cat == 'Teknoloji' else (20 if cat in ('Ev & Yaşam', 'Moda', 'Kozmetik') else per_subcat)
        for subcat_name, queries in subcats:
            if subcat_name == 'Mouse & Akıllı Saat & Ses':
                subcat_cap = 12
            elif subcat_name in ('Ayakkabı & Sneaker', 'Kahve & Termos'):
                subcat_cap = 22
            else:
                subcat_cap = target_for_cat
            subcat_count = 0
            for q in queries:
                if subcat_count >= subcat_cap:
                    break
                url = f"https://www.amazon.com.tr/s?k={std_requests.utils.quote(q)}&s=exact-aware-popularity-rank"
                try:
                    cards = []
                    for _ in range(2):
                        r = session.get(
                            url,
                            impersonate='chrome120',
                            headers=headers,
                            timeout=10,
                            verify=False,
                        )
                        if r.status_code == 200:
                            soup = BeautifulSoup(r.text, 'html.parser')
                            cards = soup.select('div.s-result-item[data-asin]')
                            if len(cards) > 4:
                                break
                        time.sleep(0.4)

                    for card in cards:
                        if subcat_count >= subcat_cap:
                            break
                        asin = (card.get('data-asin') or '').strip()
                        if len(asin) != 10 or not asin.startswith('B0') or asin in seen_asins:
                            continue
                        if 'Sponsorlu' in card.get_text():
                            continue
                        img_el = card.select_one('img.s-image')
                        if not img_el:
                            continue
                        img_url = (img_el.get('src') or '').strip()
                        if (
                            not img_url.startswith('https://m.media-amazon.com/images/I/')
                            or not img_url.endswith('.jpg')
                            or '.js' in img_url
                        ):
                            continue
                        img_url = re.sub(r'\._AC_[^.]+_\.jpg$', '._AC_UL500_.jpg', img_url)
                        title = clean_title(img_el.get('alt') or '')
                        if not is_valid_for_category(title, cat):
                            continue
                        title_key = title.lower()[:45]
                        if title_key in seen_titles:
                            continue
                        price_el = card.select_one(
                            'span.a-price:not([data-a-strike]) span.a-offscreen'
                        )
                        if not price_el:
                            continue
                        sale_val = parse_tr_price(price_el.get_text())
                        old_el = card.select_one(
                            'span.a-price[data-a-strike] span.a-offscreen'
                        )
                        orig_val = parse_tr_price(old_el.get_text()) if old_el else 0.0
                        orig, disc, rate = compute_prices(orig_val, sale_val, asin)
                        if not orig:
                            continue
                        seen_asins.add(asin)
                        seen_titles.add(title_key)
                        subcat_count += 1
                        amz_rating = 0.0
                        rat_el = card.select_one('span.a-icon-alt')
                        if rat_el:
                            rm = re.search(r'(\d+[.,]\d+)', rat_el.get_text())
                            if rm:
                                amz_rating = round(float(rm.group(1).replace(',', '.')), 1)
                        amz_reviews = 0
                        rev_el = card.select_one('a[aria-label*="derecelendirme"], span[aria-label*="derecelendirme"]')
                        if rev_el:
                            al = (rev_el.get('aria-label') or '').lower()
                            vm = re.search(r'([\d.,]+)\s*(b)?\s*derecelendirme', al)
                            if vm:
                                num_str = vm.group(1).replace('.', '').replace(',', '.') if vm.group(2) else vm.group(1).replace('.', '').replace(',', '')
                                try:
                                    amz_reviews = int(float(num_str) * (1000 if vm.group(2) else 1))
                                except Exception:
                                    amz_reviews = 0
                        amz_desc = title
                        bought_el = card.find(string=re.compile(r'satın alındı', re.I))
                        if bought_el:
                            amz_desc = f"{title} • {str(bought_el).strip()}"
                        pool[cat].append({
                            'id': f'amz-{asin}',
                            'title': title,
                            'originalPrice': orig,
                            'discountedPrice': disc,
                            'discountRate': rate,
                            'imageUrl': img_url,
                            'productUrl': f'https://www.amazon.com.tr/dp/{asin}',
                            'store': 'Amazon TR',
                            'category': cat,
                            'subCategory': subcat_name,
                            'rating': amz_rating,
                            'reviewCount': amz_reviews,
                            'description': amz_desc[:240],
                        })
                    time.sleep(0.2)
                except Exception as e:
                    print(f"  [Amazon TR Error] {q}: {e}")
    return pool


def harvest_idefix_exact(per_subcat=32):
    print(f"\n=== [POOL REFRESH] HARVESTING IDEFIX (32 Sub-Categories, target {per_subcat}/subcat) ===")
    idf_pool = {cat: [] for cat in SUBCATEGORIES}
    seen_idf_ids = set()
    seen_idf_titles = set()
    idf_headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept-Language': 'tr-TR,tr;q=0.9',
    }
    for cat, subcats in IDEFIX_SUBCATEGORIES.items():
        target_for_cat = 24 if cat == 'Teknoloji' else 24
        for subcat_name, paths in subcats:
            if subcat_name == 'Mouse & Akıllı Saat & Ses':
                subcat_cap = 12
            elif subcat_name in ('Ayakkabı & Sneaker', 'Kahve & Termos'):
                subcat_cap = 22
            else:
                subcat_cap = target_for_cat
            subcat_count = 0
            for p_url in paths:
                if subcat_count >= subcat_cap:
                    break
                for page_no in (1, 2):
                    if subcat_count >= subcat_cap:
                        break
                    sep = '&' if '?' in p_url else '?'
                    full_url = f"https://www.idefix.com{p_url}{sep}siralama=desc_score_best_selling&sayfa={page_no}"
                    try:
                        r = std_requests.get(full_url, headers=idf_headers, verify=False, timeout=8)
                        if r.status_code != 200 or '__NEXT_DATA__' not in r.text:
                            continue
                        soup = BeautifulSoup(r.text, 'html.parser')
                        s = soup.find('script', id='__NEXT_DATA__')
                        if not s or not s.string:
                            continue
                        d = json.loads(s.string)
                        pp = d.get('props', {}).get('pageProps', {})
                        items = (
                            (pp.get('categoryData') or {}).get('items')
                            or (pp.get('landingData') or {}).get('items')
                            or []
                        )
                        for it in items:
                            if subcat_count >= subcat_cap:
                                break
                            variants = it.get('variants') or [it]
                            v = variants[0]
                            vid = str(v.get('id') or it.get('id') or '').strip()
                            title = clean_title(v.get('name') or it.get('name') or '')
                            if not vid or vid in seen_idf_ids or not is_valid_for_category(title, cat):
                                continue
                            if title.lower()[:45] in seen_idf_titles:
                                continue
                            handle = (v.get('handleUrl') or it.get('handleUrl') or '').strip().lstrip('/')
                            if not handle:
                                continue
                            prod_url = f"https://www.idefix.com/{handle}"
                            imgs = v.get('images') or it.get('images') or []
                            if not imgs:
                                continue
                            img_url = (imgs[0].get('src') or '').replace('{size}', '600/600/').strip()
                            if not img_url.startswith('https://'):
                                continue
                            orig_val = max(
                                float(v.get('price') or 0),
                                float(v.get('thirtyDaysLowPrice') or 0),
                            )
                            sale_val = float(v.get('discountedSalesPrice') or v.get('price') or 0)
                            orig, disc, rate = compute_prices(orig_val, sale_val, vid)
                            if not orig:
                                continue
                            seen_idf_ids.add(vid)
                            seen_idf_titles.add(title.lower()[:45])
                            subcat_count += 1
                            idf_rating = round(float(v.get('customerReviewRating') or it.get('customerReviewRating') or 0), 1)
                            idf_reviews = int(v.get('customerReviewCount') or it.get('customerReviewCount') or 0)
                            idf_brand = str(it.get('brandName') or '').strip()
                            idf_desc = title
                            if idf_brand and idf_brand.lower() not in title.lower():
                                idf_desc = f"{idf_brand} — {title}"
                            idf_pool[cat].append({
                                'id': f'idefix-{vid}',
                                'title': title,
                                'originalPrice': orig,
                                'discountedPrice': disc,
                                'discountRate': rate,
                                'imageUrl': img_url,
                                'productUrl': prod_url,
                                'store': 'Idefix',
                                'category': cat,
                                'subCategory': subcat_name,
                                'rating': idf_rating,
                                'reviewCount': idf_reviews,
                                'description': idf_desc[:240],
                            })
                        time.sleep(0.12)
                    except Exception as e:
                        print(f"  [Idefix Error] {p_url} p{page_no}: {e}")
    return idf_pool


def merge_and_save_pool(fresh_pool, filename, store_label, target_per_cat=240):
    path = os.path.join('backend', 'pool', filename)
    existing_pool = {cat: [] for cat in SUBCATEGORIES}
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                existing_pool = json.load(f)
        except Exception:
            pass

    merged_pool = {cat: [] for cat in SUBCATEGORIES}
    for cat in SUBCATEGORIES:
        fresh_items = fresh_pool.get(cat, [])
        old_items = existing_pool.get(cat, [])
        fresh_by_id = {it['id']: it for it in fresh_items}

        combined = list(fresh_items)
        seen_ids = {it['id'] for it in combined}
        seen_titles = {it['title'].lower()[:45] for it in combined}

        for old_it in old_items:
            if old_it['id'] in fresh_by_id:
                continue
            if old_it['id'] not in seen_ids and old_it['title'].lower()[:45] not in seen_titles:
                combined.append(old_it)
                seen_ids.add(old_it['id'])
                seen_titles.add(old_it['title'].lower()[:45])

        if cat == 'Teknoloji':
            type_counts = {'mouse': 0, 'watch': 0, 'speaker': 0, 'webcam': 0}
            filtered = []
            for it in combined:
                tl = it.get('title', '').lower()
                t_key = None
                if any(k in tl for k in ('mouse', 'fare')) and 'pad' not in tl:
                    t_key = 'mouse'
                elif any(k in tl for k in ('akıllı saat', 'bileklik', 'smartwatch', 'watch', 'mi band', 'fitbit')):
                    t_key = 'watch'
                elif any(k in tl for k in ('hoparlör', 'speaker', 'soundbar')):
                    t_key = 'speaker'
                elif any(k in tl for k in ('webcam', 'web kamera')):
                    t_key = 'webcam'
                if t_key is not None:
                    if type_counts[t_key] >= 12:
                        continue
                    type_counts[t_key] += 1
                filtered.append(it)
            combined = filtered
        elif cat == 'Moda':
            shoe_cnt = 0
            filtered = []
            for it in combined:
                tl = it.get('title', '').lower()
                if any(k in tl for k in ('ayakkabı', 'sneaker', 'bot ', 'çizme', 'terlik', 'sandalet', 'koşu ayakkab')):
                    if shoe_cnt >= 24:
                        continue
                    shoe_cnt += 1
                filtered.append(it)
            combined = filtered
        elif cat == 'Ev & Yaşam':
            coffee_cnt = 0
            filtered = []
            for it in combined:
                tl = it.get('title', '').lower()
                if any(k in tl for k in ('kahve', 'termos', 'matara', 'fincan')):
                    if coffee_cnt >= 24:
                        continue
                    coffee_cnt += 1
                filtered.append(it)
            combined = filtered

        merged_pool[cat] = combined[: target_per_cat + 15]

    verified_pool = verify_pool_images(merged_pool, store_label)
    for cat in SUBCATEGORIES:
        verified_pool[cat] = verified_pool[cat][:target_per_cat]

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(verified_pool, f, ensure_ascii=False, indent=2)

    counts = {cat: len(verified_pool[cat]) for cat in SUBCATEGORIES}
    print(f"Saved {filename}: {counts} (Total: {sum(counts.values())})")


def refresh_all_master_pools():
    print("\n========================================================")
    print("  STARTING 48-HOUR (2-DAY) MASTER POOL REFRESH (1,330)")
    print("========================================================")
    try:
        amz_fresh = harvest_amazon_with_warmup()
        merge_and_save_pool(amz_fresh, 'pool_amazon.json', 'Amazon TR')
    except Exception as e:
        print(f"Amazon TR pool refresh warning: {e}")

    try:
        hb_fresh = harvest_hepsiburada()
        merge_and_save_pool(hb_fresh, 'pool_hepsiburada.json', 'Hepsiburada')
    except Exception as e:
        print(f"Hepsiburada pool refresh warning: {e}")

    try:
        idf_fresh = harvest_idefix_exact()
        merge_and_save_pool(idf_fresh, 'pool_idefix.json', 'Idefix')
    except Exception as e:
        print(f"Idefix pool refresh warning: {e}")

    print("========================================================")
    print("  48-HOUR MASTER POOL REFRESH COMPLETED SUCCESSFULLY")
    print("========================================================\n")


if __name__ == '__main__':
    refresh_all_master_pools()
