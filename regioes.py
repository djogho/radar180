"""Dicionário de lugares: descobre de que região a notícia FALA (não onde o veículo fica)."""
import re, unicodedata

def limpar(t):
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()

# termos já sem acento, em português, inglês, espanhol e francês
TERMOS = {
"África": """africa african africans africano africana africanos africanas africain africaine afrique uniao-africana nigeria nigerian nigeriano nigeriana lagos abuja
 kenya kenyan quenia queniano kenia nairobi ghana ghanaian gana ganes ghanes accra ethiopia ethiopian etiopia etiope addis-ababa south-africa south-african africa-do-sul sul-africano sudafrica
 pretoria johannesburg johanesburgo cape-town egypt egyptian egito egipcio egipto cairo morocco moroccan marrocos marroquino marruecos maroc rabat algeria argelia algerie
 tunisia tunisie tunis libya libia libye sudan sudanese sudao sudanes soudan khartoum south-sudan sudao-do-sul senegal senegales dakar mali bamako niger niamey burkina-faso burkina
 ivory-coast cote-d-ivoire costa-do-marfim abidjan cameroon camaroes cameroun gabon gabao congo rdc drc kinshasa goma rwanda ruanda kigali burundi uganda kampala tanzania
 dar-es-salaam zambia lusaka zimbabwe zimbabue harare mozambique mocambique maputo angola angolan angolano luanda namibia botswana lesotho eswatini malawi madagascar mauritius
 mauricio-ilhas somalia somali mogadishu djibouti eritrea eritreia liberia sierra-leone serra-leoa guinea-bissau guine-bissau guine gambia togo benin cape-verde cabo-verde
 cabo-verdiano sao-tome chad tchad mauritania sahel ecowas cedeao african-union""",
"América do Sul": """argentina argentine argentino argentinos milei buenos-aires uruguay uruguai uruguaio montevideo montevideu paraguay paraguai paraguaio asuncion assuncao chile chilean
 chileno bolivia bolivian boliviano la-paz peru peruvian peruano colombia colombian colombiano bogota venezuela venezuelan venezuelano caracas ecuador equador ecuadorian
 equatoriano quito guyana guiana suriname mercosur mercosul latin-america america-latina south-america america-do-sul andean""",
"México, América Central e Caribe": """mexico mexican mexicano mexicana sheinbaum cuba cuban cubano havana haiti haitian haitiano jamaica guatemala honduras el-salvador bukele nicaragua costa-rica
 panama dominican-republic republica-dominicana caribbean caribe trinidad barbados puerto-rico porto-rico belize caricom""",
"Canadá": """canada canadian canadians canadense canadenses canadiense ottawa toronto quebec carney alberta montreal vancouver""",
"Europa além do centro": """poland polish polonia polones ukraine ukrainian ucrania ucraniano kyiv kiev hungary hungria romania romenia bulgaria serbia servia kosovo bosnia croatia croacia slovenia
 eslovenia slovakia eslovaquia czech tcheca tchequia moldova moldavia belarus lithuania lituania latvia letonia estonia finland finlandia sweden suecia norway noruega denmark
 dinamarca iceland islandia ireland irlanda portugal portuguese lisbon lisboa greece greek grecia cyprus chipre malta albania montenegro macedonia georgia-tbilisi tbilisi armenia
 azerbaijan azerbaijao balkans balcas""",
"Europa central (grandes)": """germany german alemanha alemao alemania berlin berlim merz france french franca frances macron paris united-kingdom britain british reino-unido britanico london londres
 starmer italy italian italia italiano rome roma meloni spain spanish espanha espanhol espana madrid netherlands dutch holanda belgium belgica austria switzerland suica
 europe europa european europeu european-union uniao-europeia brussels bruxelas vatican vaticano""",
"Índia e Sul da Ásia": """india indian indiano modi new-delhi delhi mumbai pakistan paquistao bangladesh sri-lanka nepal bhutan maldives afghanistan afeganistao taliban""",
"China e Leste da Ásia": """china chinese chines xi-jinping beijing pequim shanghai hong-kong taiwan japan japanese japao tokyo toquio korea coreia corea seoul seul pyongyang mongolia""",
"Sudeste Asiático e Oceania": """indonesia indonesian vietnam vietna thailand tailandia philippines filipinas malaysia malasia singapore singapura myanmar mianmar cambodia camboja laos asean
 australia australian australiano new-zealand nova-zelandia fiji pacific-islands papua""",
"Oriente Médio": """israel israeli israelense netanyahu eisenkot gaza palestinian palestino palestina west-bank cisjordania iran iranian iraniano tehran teera iraq iraque syria siria lebanon libano
 hezbollah saudi arabia-saudita riyadh riad yemen iemen houthi houthis qatar catar uae emirates emirados jordan jordania turkey turkiye turquia erdogan oman kuwait bahrain""",
"Rússia e Ásia Central": """russia russian russo rusia putin moscow moscou kremlin kazakhstan cazaquistao uzbekistan uzbequistao kyrgyzstan tajikistan turkmenistan""",
"Estados Unidos": """united-states u.s. us-senate us-president usa eua estados-unidos american-president trump washington white-house casa-branca pentagon pentagono federal-reserve
 us-congress florida texas iowa mississippi mississipi midterms democratas republicanos norte-americanas california new-york nova-york wall-street norte-americano estadounidense""",
"Brasil": """brazil brazilian brasil brasileiro brasileira lula brasilia sao-paulo rio-de-janeiro""",
}
def _flex(x):
    """aceita feminino e plural: chines -> chinesa/chineses, russo -> russas"""
    e = re.escape(x).replace(r"\ ", r"[\s\-']+")
    if x.endswith("o") and len(x) > 4: return e[:-1] + "[oa]s?"
    if x.endswith("es") and len(x) > 4: return e + "(?:a|as|es)?"
    return e + "s?"
_RE = {}
for r, t in TERMOS.items():
    ts = sorted({x.replace("-", " ") for x in t.split()}, key=len, reverse=True)
    _RE[r] = re.compile(r"(?<![a-z0-9])(" + "|".join(_flex(x) for x in ts) + r")(?![a-z0-9])")

DESENV = re.compile(r"(?<![a-z])(" + "|".join("""health vaccin hospital school educat universit student women girls startup innovat solar renewable energy infrastructure railway
 agricultur farmer invest growth econom trade export technolog launch build electri water climate conservation scholarship literacy
 saude vacina escola educac educaci universidad mulher mujer nina inovac innovaci energia infraestrutura infraestructura ferrovia agricult invers investiment crescimento
 crecimiento comerci exporta tecnolog inaugur sante ecole femme eau croissance""".split()) + ")")
CRISE = re.compile(r"(?<![a-z])(" + "|".join("""kill dead death attack war bomb murder massacre coup clash rebel militia terror kidnap gunm strike shot famine violence
 morto morte mata ataque guerra bomba golpe milicia sequestro fome violencia muert asesin tiroteo secuestr hambre tue mort attaque""".split()) + ")")

def regioes(titulo, resumo=""):
    """Regiões citadas, da mais forte para a mais fraca (título vale 3x)."""
    a, b = limpar(titulo), limpar(resumo)
    p = {r: 3 * len(rx.findall(a)) + min(2, len(rx.findall(b))) for r, rx in _RE.items()}
    return [r for r, v in sorted(p.items(), key=lambda x: -x[1]) if v]

def pegada(texto):
    t = limpar(texto)
    d, c = len(DESENV.findall(t)), len(CRISE.findall(t))
    return "desenvolvimento" if d and d > c else "crise" if c else "geral"
