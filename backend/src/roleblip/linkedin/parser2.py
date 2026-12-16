import json
import re
from bs4 import BeautifulSoup
import requests


def parsear_oferta_linkedin(url):
    match = re.search(r"(?:view/|jobPosting/|-)(\d+)", url.rstrip("/"))
    if not match:
        raise ValueError("No se encontró un ID válido en la URL.")

    job_id = match.group(1)
    api_url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    }

    resp = requests.get(api_url, headers=headers, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    # 1. Título: busca cualquier h1 o h2 principal
    title_el = soup.find(["h1", "h2"], class_=re.compile(r"title", re.I)) or soup.find(["h1", "h2"])
    title = title_el.get_text(strip=True) if title_el else None

    # 2. Empresa y Ubicación: en este endpoint suelen ir dentro de bloques "topcard__flavor"
    flavors = [
        el.get_text(strip=True)
        for el in soup.find_all(["a", "span"], class_=re.compile(r"topcard__org-name|topcard__flavor"))
        if el.get_text(strip=True)
    ]
    # Eliminamos duplicados manteniendo el orden (el 1º suele ser empresa, el 2º ubicación)
    flavors_unicos = list(dict.fromkeys(flavors))
    company = flavors_unicos[0] if len(flavors_unicos) > 0 else None
    location = flavors_unicos[1] if len(flavors_unicos) > 1 else None

    # 3. Fecha y candidatos
    posted_el = soup.find(class_=re.compile(r"posted-time-ago", re.I))
    applicants_el = soup.find(class_=re.compile(r"num-applicants", re.I))

    # 4. Criterios (Jornada, Nivel, Sector, Función)
    criterios = {}
    for item in soup.find_all("li", class_=re.compile(r"job-criteria-item")):
        h3 = item.find("h3")
        span = item.find("span")
        if h3 and span:
            criterios[h3.get_text(strip=True)] = span.get_text(strip=True)

    # 5. Descripción completa ("About the job")
    desc_el = soup.find("div", class_=re.compile(r"show-more-less-html__markup|description__text"))
    if desc_el:
        for br in desc_el.find_all("br"):
            br.replace_with("\n")
        for li in desc_el.find_all("li"):
            li.insert_before("\n• ")
        descripcion = desc_el.get_text(separator="\n").strip()
    else:
        descripcion = None

    resultado = {
        "job_id": job_id,
        "title": title,
        "company": company,
        "location": location,
        "posted_time": posted_el.get_text(strip=True) if posted_el else None,
        "applicants": applicants_el.get_text(strip=True) if applicants_el else None,
        "criteria": criterios,
        "about_the_job": descripcion,
    }

    # Diagnóstico rápido si sigue saliendo vacío
    if not title and not descripcion:
        print("⚠️ No se encontraron etiquetas de oferta. HTML recibido (primeros 500 caracteres):")
        print(resp.text[:500])

    return resultado

if __name__ == "__main__":
    # url = "https://www.linkedin.com/comm/jobs/view/4501230923/?trackingId=xaoorve93VODUL5TUXnDUg%3D%3D&refId=UNFMaWzf%2Flqa5SOijvJthQ%3D%3D&lipi=urn%3Ali%3Apage%3Aemail_email_job_alert_digest_01%3B5fMvPgh%2BTyuzFvGAXPujQQ%3D%3D&midToken=AQH1HFilrhqVZw&midSig=3r7CwlBJ5E7cA1&trk=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_1_jobid_4501230923_ssid_9194183626_fmid_46kmaf~mxq9h039~ny_crv_8&trkEmail=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_1_jobid_4501230923_ssid_9194183626_fmid_46kmaf~mxq9h039~ny_crv_8-null-46kmaf~mxq9h039~ny-null-null&eid=46kmaf-mxq9h039-ny&otpToken=ZjE0OTc2ZWEzNzMyZTFkYThkOTk2MTI4ODA1N2Q4ZWFiMWZjNTlkNzJhNjA4NGM2ZThhNjNhNzJmNWVlN2VlZjU5MTRmNTc5YmFlM2I5Mzg0OWUyNzFlNzNjOWQ1ODZiMmM3MTgyMTM2YzIxYmYzMjNkMWY4NjIyOWI4MTkyOTgzZDQ5MDQxMDg2YzM3YSwyLDE%3D"
    url = "https://www.linkedin.com/comm/jobs/view/4492396642/?trackingId=rKfW8X2C16Km4%2FnbHAtSAw%3D%3D&refId=uR3UH3qWBPyZhXLY9WkiGg%3D%3D&lipi=urn%3Ali%3Apage%3Aemail_email_job_alert_digest_01%3B6ATYizBhTbmb3UmTM%2B%2FMfQ%3D%3D&midToken=AQH1HFilrhqVZw&midSig=3K6rjfU0z85IA1&trk=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_3_jobid_4492396642_ssid_9118888330_fmid_46kmaf~mxou15oc~7h_crv_7&trkEmail=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_3_jobid_4492396642_ssid_9118888330_fmid_46kmaf~mxou15oc~7h_crv_7-null-46kmaf~mxou15oc~7h-null-null&eid=46kmaf-mxou15oc-7h&otpToken=MGMxNTI5NmU5Y2IyMjNkYjQ0NWIxZjcyN2M2ODQ2MjJjNmVjZTNjOTBmMTAzMzNkNzllYmVmNWZhZGU2MGRjMTkzZDQxNjZjMjI4ZjdhN2YxNWMxOWE5NzFmM2NjNTRhNzhlZjdiNWVlZjNmNGI3OTAwZDU5OWQ4ZDk3MzI5MWYwN2JjMjJjMDlkZGIxMCwyLDE%3D"
    datos = parsear_oferta_linkedin(url)
    print(json.dumps(datos, indent=2, ensure_ascii=False))
    