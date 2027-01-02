#!/usr/bin/env python3
"""Radar 180: lê os veículos, junta quem está contando a mesma história e monta a pauta por região.
Uso: python3 radar.py [--horas 30] [--fontes fontes.csv]
Se existir feedly.opml na pasta, as fontes do Feedly entram junto."""
import argparse, calendar, concurrent.futures as cf, csv, datetime as dt, glob, html, json, os, re, socket, urllib.request
import xml.etree.ElementTree as ET
import feedparser
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from regioes import TERMOS, limpar, regioes, pegada, ruido

BAHIA = dt.timezone(dt.timedelta(hours=-3))
SATURADAS = {"Estados Unidos", "Europa central (grandes)"}
RODIZIO = ["México, América Central e Caribe", "Índia e Sul da Ásia", "Canadá", "China e Leste da Ásia",
           "Europa além do centro", "Sudeste Asiático e Oceania", "Índia e Sul da Ásia"]  # seg..dom
PARE = "the a an of to in on for and or is are as at by with from after over says say new its it be has have his her who will o os as um uma de do da dos das em no na nos nas e que com por para se ao mais el la los las un una del y en con su al le les des du et est dans pour sur une".split()

def marca(v):  # AllAfrica Saúde e AllAfrica Mulheres contam como um veículo só
    for m in ("AllAfrica", "Al Jazeera", "BBC", "The Guardian", "France 24", "RFI", "ONU News", "Clarín", "Der Spiegel", "Financial Times", "New York Times", "NPR",
              "El País", "Le Monde diplomatique", "Le Monde"):
        if v.startswith(m): return m
    return "Deutsche Welle" if v.startswith("DW") else v

def ler_fontes(arq, opml="feedly.opml"):
    with open(arq, encoding="utf-8") as f: fontes = [dict(r) for r in csv.DictReader(f)]
    vistas = {f["url"].rstrip("/") for f in fontes}
    if os.path.exists(opml):
        def anda(no, pasta):
            for o in no.findall("outline"):
                u = o.get("xmlUrl")
                if not u: anda(o, o.get("title") or o.get("text") or pasta); continue
                if u.rstrip("/") in vistas or not u.startswith("http"): continue
                vistas.add(u.rstrip("/"))
                nome = o.get("title") or o.get("text") or u
                r = regioes(pasta, nome)
                fontes.append({"regiao": pasta if pasta in TERMOS else (r[0] if r else "Mundo"), "veiculo": nome, "url": u})
        anda(ET.parse(opml).getroot().find("body"), "")
    return fontes

def baixar(f):
    try:
        req = urllib.request.Request(f["url"], headers={"User-Agent": "Radar180/1.0 (leitor RSS)", "Accept": "application/rss+xml, application/xml, */*"})
        with urllib.request.urlopen(req, timeout=25) as r: d = feedparser.parse(r.read())
        return f, d.entries[:60], "" if d.entries else "sem itens"
    except Exception as e:
        return f, [], f"{type(e).__name__}: {e}"[:90]

def texto(x): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(x or ""))).strip()

def coletar(fontes, horas, agora):
    itens, saude, vistos = [], [], set()
    with cf.ThreadPoolExecutor(12) as ex:
        for f, ents, erro in ex.map(baixar, fontes):
            n, limite = 0, int(f.get('horas') or horas)
            for pos, e in enumerate(ents):
                quando = e.get("published_parsed") or e.get("updated_parsed")
                if not quando: continue
                q = dt.datetime.fromtimestamp(calendar.timegm(quando), dt.timezone.utc)
                if not dt.timedelta(hours=-3) <= agora - q <= dt.timedelta(hours=limite): continue
                t, link = texto(e.get("title")), e.get("link", "")
                if len(t) < 15: continue
                n += 1
                if link in vistos: continue
                vistos.add(link)
                res = texto(e.get("summary"))[:400]
                r = regioes(t, res) or ([f["regiao"]] if f["regiao"] in TERMOS else [])
                itens.append({"titulo": t, "resumo": res, "link": link, "veiculo": f["veiculo"], "marca": marca(f["veiculo"]),
                              "local": f["regiao"], "pos": pos, "quando": q.isoformat(), "regioes": r})
            if ents and not n: erro = "abriu, mas nada recente"
            saude.append({"veiculo": f["veiculo"], "regiao": f["regiao"], "recentes": n, "erro": erro, "url": f["url"]})
    return itens, saude

def agrupar(itens, corte=0.72):
    # títulos em outro alfabeto (árabe) não têm termos para comparar: cada um vira um grupo próprio
    sem = [i for i in itens if not re.search(r"[a-z]{3,}", limpar(i["titulo"]))]
    itens = [i for i in itens if re.search(r"[a-z]{3,}", limpar(i["titulo"]))]
    if len(itens) < 2: return [[i] for i in itens + sem]
    docs = [limpar(i["titulo"] + " " + i["titulo"] + " " + i["resumo"][:160]) for i in itens]
    X = TfidfVectorizer(stop_words=PARE, sublinear_tf=True, token_pattern=r"(?u)\b[a-z0-9]{3,}\b").fit_transform(docs)
    rot = AgglomerativeClustering(n_clusters=None, distance_threshold=corte, metric="cosine", linkage="average").fit_predict(X.toarray())
    g = {}
    for i, r in zip(itens, rot): g.setdefault(r, []).append(i)
    return juntar_idiomas(list(g.values())) + [[i] for i in sem]

def sinais(grupo):
    """Nomes próprios e números do título: servem para casar a mesma história em línguas diferentes."""
    s = set()
    for i in grupo:
        pal = i["titulo"].split()
        for k, p in enumerate(pal):
            q = re.sub(r"[^a-z0-9]", "", limpar(p))
            if (q.isdigit() and int(q) > 12 and q not in ("2025", "2026", "2027")) or (k and p[:1].isupper() and len(q) >= 5): s.add(q[:7])
    return s

def juntar_idiomas(gs):
    sig = [sinais(g) for g in gs]
    regs = [next((i["regioes"][0] for i in g if i["regioes"]), "") for g in gs]
    freq = {}
    for s in sig:
        for t in s: freq[t] = freq.get(t, 0) + 1
    pai = list(range(len(gs)))
    def raiz(x):
        while pai[x] != x: x = pai[x]
        return x
    for a in range(len(gs)):
        for b in range(a):
            if regs[a] != regs[b] or not regs[a]: continue
            comum = [t for t in sig[a] & sig[b] if freq[t] <= 25]
            forte = sum(freq[t] <= 8 for t in comum)
            if len(comum) >= 3 or (len(comum) == 2 and forte >= 1 and min(len(sig[a]), len(sig[b])) <= 6): pai[raiz(a)] = raiz(b)
    out = {}
    for k, g in enumerate(gs): out.setdefault(raiz(k), []).extend(g)
    return list(out.values())

def resumir(grupo, agora):
    marcas = sorted({i["marca"] for i in grupo})
    peso = {}
    for i in grupo:
        for k, r in enumerate(i["regioes"][:3]): peso[r] = peso.get(r, 0) + (3, 1, .5)[k]
    regs = sorted(peso, key=peso.get, reverse=True)
    principal = min(grupo, key=lambda i: (i["pos"], i["quando"]))
    idade = min((agora - dt.datetime.fromisoformat(i["quando"])).total_seconds() / 3600 for i in grupo)
    destaque = max(0, 1 - principal["pos"] / 20)
    return {"titulo": principal["titulo"], "resumo": principal["resumo"], "regiao": regs[0] if regs else "Sem país definido", "regioes": regs[:3],
            "tipo": pegada(principal["titulo"], principal["resumo"][:300]), "ruido": sum(ruido(i["titulo"], i["link"]) for i in grupo) * 2 >= len(grupo),
            "n_veiculos": len(marcas), "veiculos": marcas,
            "locais": len({i["local"] for i in grupo}),
            "nota": round(3 * len(marcas) + 1.5 * len({i["local"] for i in grupo}) + 2 * destaque + max(0, 1 - idade / 24), 2),
            "links": [{"veiculo": i["veiculo"], "titulo": i["titulo"], "link": i["link"]} for i in sorted(grupo, key=lambda i: i["pos"])][:8]}

def montar(h, agora):
    """Quatro vagas do dia, três opções para cada uma."""
    dia = agora.astimezone(BAHIA).weekday()
    usados = set()
    def pega(filtro, n=3, chave=lambda x: x["nota"]):
        out = sorted((x for x in h if id(x) not in usados and not x["ruido"] and filtro(x)), key=chave, reverse=True)[:n]
        usados.update(id(x) for x in out); return out
    af = lambda x: x["regiao"] == "África"
    dev = lambda x: x["nota"] + (7 if x["tipo"] == "desenvolvimento" else 0) + (0 if len(x["regioes"]) > 1 or x["n_veiculos"] > 1 else -1)
    am = lambda x: x["regiao"] == "América do Sul"
    rod = RODIZIO[dia]
    v = {"nao_ignorar": [x for x in pega(lambda x: x["n_veiculos"] >= 3)],
         "africa": pega(af, chave=dev), "america_do_sul": pega(am, chave=dev),
         "rodizio": pega(lambda x: x["regiao"] == rod, chave=dev)}
    return v, rod

def main():
    a = argparse.ArgumentParser(); a.add_argument("--horas", type=int, default=30); a.add_argument("--fontes", default="fontes.csv"); a.add_argument("--saida", default="pauta")
    a = a.parse_args(); agora = dt.datetime.now(dt.timezone.utc)
    fontes = ler_fontes(a.fontes)
    itens, saude = coletar(fontes, a.horas, agora)
    hist = sorted((resumir(g, agora) for g in agrupar(itens)), key=lambda x: -x["nota"])
    vagas, rod = montar(hist, agora)
    por_regiao = {r: [x for x in hist if x["regiao"] == r and not x["ruido"]][:10] for r in TERMOS}
    cont = {r: sum(x["regiao"] == r for x in hist) for r in TERMOS}
    hora = agora.astimezone(BAHIA)
    os.makedirs(a.saida, exist_ok=True)
    pac = {"gerado": hora.isoformat(timespec="minutes"), "noticias_lidas": len(itens), "historias": len(hist), "rodizio_do_dia": rod,
           "vagas": vagas, "por_regiao": por_regiao, "contagem": cont, "fontes": saude}
    for nome in ("ultima", hora.strftime("%Y-%m-%d_%Hh")):
        with open(f"{a.saida}/{nome}.json", "w", encoding="utf-8") as f: json.dump(pac, f, ensure_ascii=False, indent=1)
    for velho in sorted(glob.glob(f"{a.saida}/20*.json"))[:-90]: os.remove(velho)
    L = [f"# Radar 180: {hora:%d/%m/%Y, %Hh%M}", "", f"{len(itens)} notícias lidas, {len(hist)} histórias. Rodízio de hoje: **{rod}**.", ""]
    def bloco(t, xs):
        L.extend([f"## {t}", ""])
        if not xs: L.extend(["Nada encontrado nesta rodada.", ""])
        for x in xs:
            L.append(f"- **{x['titulo']}** ({x['regiao']}, {x['tipo']}, {x['n_veiculos']} veículo{'s' if x['n_veiculos'] > 1 else ''}: {', '.join(x['veiculos'][:6])}) [abrir]({x['links'][0]['link']})")
        L.append("")
    bloco("Não dá para ignorar", vagas["nao_ignorar"]); bloco("África", vagas["africa"]); bloco("América do Sul", vagas["america_do_sul"]); bloco(f"Rodízio: {rod}", vagas["rodizio"])
    L += ["## Mais opções por região", ""]
    for r, xs in por_regiao.items(): L += [f"### {r} ({cont[r]})", ""] + [f"- {x['titulo']} ({x['tipo']}, {x['n_veiculos']}) [abrir]({x['links'][0]['link']})" for x in xs] + [""]
    ruins = [s for s in saude if s["erro"]]
    L += [f"## Fontes com problema ({len(ruins)} de {len(saude)})", ""] + [f"- {s['veiculo']}: {s['erro']}" for s in ruins]
    with open(f"{a.saida}/ultima.md", "w", encoding="utf-8") as f: f.write("\n".join(L) + "\n")
    print(f"{len(itens)} notícias, {len(hist)} histórias, {len(ruins)} de {len(saude)} fontes com problema")
    if not itens: raise SystemExit("Nenhuma notícia lida: verifique as fontes.")

if __name__ == "__main__": main()
