import json
import re
from bs4 import BeautifulSoup
import requests


def parsear_oferta_linkedin(url):
    match = re.search(r"/view/(\d+)", url)
    if not match:
        raise ValueError("URL no válida: no se encontró el ID.")

    job_id = match.group(1)
    api_url = f"https://linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    resp = requests.get(api_url, headers=headers)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    def texto_limpio(selector):
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else None

    # 1. Extraer criterios adicionales (Jornada, Nivel, Sector, Función)
    criterios = {}
    for item in soup.select("li.description__job-criteria-item"):
        clave = item.select_one("h3.description__job-criteria-subheader")
        valor = item.select_one("span.description__job-criteria-text")
        if clave and valor:
            criterios[clave.get_text(strip=True)] = valor.get_text(strip=True)

    # 2. Extraer y formatear el "About the job" entero
    desc_el = soup.select_one("div.show-more-less-html__markup")
    if desc_el:
        for br in desc_el.find_all("br"):
            br.replace_with("\n")
        for li in desc_el.find_all("li"):
            li.insert_before("\n• ")
        descripcion = desc_el.get_text(separator="\n").strip()
    else:
        descripcion = None

    # 3. Enlace directo a la solicitud externa (si no es Easy Apply)
    apply_link_el = soup.select_one("a.apply-button")
    apply_url = apply_link_el["href"] if apply_link_el else None

    return {
        "job_id": job_id,
        "title": texto_limpio("h2.top-card-layout__title"),
        "company": texto_limpio("a.topcard__org-name-link"),
        "location": texto_limpio("span.topcard__flavor--bullet"),
        "posted_time": texto_limpio("span.posted-time-ago__text"),
        "applicants": texto_limpio("span.num-applicants__caption"),
        "salary": texto_limpio("div.salary"),
        "criteria": criterios,
        "external_apply_url": apply_url,
        "about_the_job": descripcion,
    }


if __name__ == "__main__":
    url = "https://www.linkedin.com/comm/jobs/view/4501230923/?trackingId=xaoorve93VODUL5TUXnDUg%3D%3D&refId=UNFMaWzf%2Flqa5SOijvJthQ%3D%3D&lipi=urn%3Ali%3Apage%3Aemail_email_job_alert_digest_01%3B5fMvPgh%2BTyuzFvGAXPujQQ%3D%3D&midToken=AQH1HFilrhqVZw&midSig=3r7CwlBJ5E7cA1&trk=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_1_jobid_4501230923_ssid_9194183626_fmid_46kmaf~mxq9h039~ny_crv_8&trkEmail=eml-email_job_alert_digest_01-primary_job_list-0-jobcard_body_text_1_jobid_4501230923_ssid_9194183626_fmid_46kmaf~mxq9h039~ny_crv_8-null-46kmaf~mxq9h039~ny-null-null&eid=46kmaf-mxq9h039-ny&otpToken=ZjE0OTc2ZWEzNzMyZTFkYThkOTk2MTI4ODA1N2Q4ZWFiMWZjNTlkNzJhNjA4NGM2ZThhNjNhNzJmNWVlN2VlZjU5MTRmNTc5YmFlM2I5Mzg0OWUyNzFlNzNjOWQ1ODZiMmM3MTgyMTM2YzIxYmYzMjNkMWY4NjIyOWI4MTkyOTgzZDQ5MDQxMDg2YzM3YSwyLDE%3D"
    datos = parsear_oferta_linkedin(url)
    print(json.dumps(datos, indent=2, ensure_ascii=False))
    