import json
import random
import re
import time
from bs4 import BeautifulSoup
import requests

# Perfiles coherentes de navegadores reales (evita mezclar User-Agent de Mac con cabeceras de Windows)
PERFILES_NAVEGADOR = [
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Referer": "https://google.com",
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
        "Sec-Ch-Ua": '"Chromium";v="130", "Google Chrome";v="130", "Not?A_Brand";v="99"',
        "Sec-Ch-Ua-Platform": '"macOS"',
        "Referer": "https://linkedin.com",
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101"
            " Firefox/133.0"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        ),
        "Accept-Language": "es-ES,es;q=0.8,en-US;q=0.5,en;q=0.3",
        "Referer": "https://duckduckgo.com",
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15"
            " (KHTML, like Gecko) Version/18.1 Safari/605.1.15"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9",
        "Referer": "https://google.es",
    },
]


def pausa_humana_larga(min_seg=45, max_seg=180):
    """Genera una pausa larga con decimales aleatorios (entre 45s y 3 min por defecto)."""
    espera = random.uniform(min_seg, max_seg)
    # 15% de probabilidad de simular un "descanso largo" extra (ej. ir a por un café: 4 a 8 min)
    if random.random() < 0.15:
        extra = random.uniform(240, 480)
        espera += extra
        print(f"☕ Simulando descanso largo de {espera / 60:.1f} minutos...")
    else:
        print(f"⏳ Esperando {espera:.1f} segundos antes de la siguiente petición...")
    time.sleep(espera)


def parsear_oferta_linkedin(url):
    match = re.search(r"(?:view/|jobPosting/|-)(\d+)", url.rstrip("/"))
    if not match:
        raise ValueError(f"No se encontró un ID válido en: {url}")

    job_id = match.group(1)
    api_url = f"https://linkedin.com{job_id}"

    # Selecciona un perfil completo al azar
    headers = random.choice(PERFILES_NAVEGADOR)

    resp = requests.get(api_url, headers=headers, timeout=20)

    # Si LinkedIn devuelve 429 (Too Many Requests), hacemos una pausa de enfriamiento enorme
    if resp.status_code == 429:
        print("🛑 LinkedIn devolvió 429 (límite alcanzado). Pausando 15 minutos...")
        time.sleep(900)
        return None

    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    title_el = soup.find(["h1", "h2"], class_=re.compile(r"title", re.I)) or soup.find(["h1", "h2"])
    title = title_el.get_text(strip=True) if title_el else None

    flavors = [
        el.get_text(strip=True)
        for el in soup.find_all(["a", "span"], class_=re.compile(r"topcard__org-name|topcard__flavor"))
        if el.get_text(strip=True)
    ]
    flavors_unicos = list(dict.fromkeys(flavors))
    company = flavors_unicos[0] if len(flavors_unicos) > 0 else None
    location = flavors_unicos[1] if len(flavors_unicos) > 1 else None

    posted_el = soup.find(class_=re.compile(r"posted-time-ago", re.I))
    applicants_el = soup.find(class_=re.compile(r"num-applicants", re.I))

    criterios = {}
    for item in soup.find_all("li", class_=re.compile(r"job-criteria-item")):
        h3 = item.find("h3")
        span = item.find("span")
        if h3 and span:
            criterios[h3.get_text(strip=True)] = span.get_text(strip=True)

    desc_el = soup.find("div", class_=re.compile(r"show-more-less-html__markup|description__text"))
    if desc_el:
        for br in desc_el.find_all("br"):
            br.replace_with("\n")
        for li in desc_el.find_all("li"):
            li.insert_before("\n• ")
        descripcion = desc_el.get_text(separator="\n").strip()
    else:
        descripcion = None

    return {
        "job_id": job_id,
        "title": title,
        "company": company,
        "location": location,
        "posted_time": posted_el.get_text(strip=True) if posted_el else None,
        "applicants": applicants_el.get_text(strip=True) if applicants_el else None,
        "criteria": criterios,
        "about_the_job": descripcion,
    }


def procesar_lista_ofertas(urls, archivo_salida="ofertas_linkedin.json"):
    resultados = []
    # Barajamos el orden de las URLs para no seguir patrones secuenciales
    urls_mezcladas = list(urls)
    random.shuffle(urls_mezcladas)

    for indice, url in enumerate(urls_mezcladas, start=1):
        print(f"[{indice}/{len(urls_mezcladas)}] Procesando: {url}")
        try:
            datos = parsear_oferta_linkedin(url)
            if datos and datos["title"]:
                resultados.append(datos)
                # Guardado incremental tras cada oferta por si cortas el script a medias
                with open(archivo_salida, "w", encoding="utf-8") as f:
                    json.dump(resultados, f, indent=2, ensure_ascii=False)
                print(f"✅ Guardada: {datos['title']} ({datos['company']})")
        except Exception as e:
            print(f"❌ Error con {url}: {e}")

        # No esperamos después de la última oferta
        if indice < len(urls_mezcladas):
            pausa_humana_larga(min_seg=60, max_seg=240)  # Entre 1 y 4 minutos por oferta

    print(f"\nProceso terminado. Total guardadas: {len(resultados)} en {archivo_salida}")


# Ejemplo de ejecución con varias URLs
lista_urls = [
    "https://linkedin.com",
    "https://linkedin.com",
]

procesar_lista_ofertas(lista_urls)
