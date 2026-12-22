"""Offline product briefs. No market data, network handlers or delivery step."""
from datetime import datetime
import json

from mas.artifacts import ArtifactStore, ArtifactStatus as A
from . import submission as sub
from .executor import TaskExecutor, Handler, Result
from .graph import TaskGraph
from .models import Task, TaskStatus as S
from .review_source import pack, sha

TEAM = "Dijital Ürünler"
PREFIX = "product-"
# The format and estimates are editorial assumptions for one person, not measurements.
FORMATS = (
    ("Haftalık planlayıcı", "Haftalık öncelikleri takip etmek zor",
     "Düşük", "1–2 iş günü", "Benzer genel planlayıcılarla karışabilir",
     "Kitleye özel doldurulmuş bir örnek", ("Haftalık hedef", "Günlük adımlar", "Hafta sonu özeti")),
    ("Karar tablosu", "Seçenekleri ortak ölçütlerle karşılaştırmak zor",
     "Orta", "2–4 iş günü", "Ücretsiz tablo şablonları alternatif olabilir",
     "Ölçüt ağırlıklarını kullanıcı belirler", ("Seçenekler", "Ağırlıklı ölçütler", "Karşılaştırma özeti")),
    ("Başlangıç rehberi", "İlk uygulamada nereden başlanacağı belirsiz",
     "Orta", "3–5 iş günü", "Ücretsiz eğitim içerikleri alternatif olabilir",
     "İlk uygulamaya eşlik eden çözümlü alıştırma", ("Kısa anlatım", "Uygulama", "Öz denetim")),
)
MONTH = "Aylık bütçe planlayıcısı"
MONTH_FORMAT = (MONTH, "Ay içindeki para akışını izlemek zor", "Orta", "2–4 iş günü",
                "Ücretsiz bütçe tabloları alternatif olabilir", "Öğrenci giderleri ve yazdırılabilir günlük",
                ("Gelir ve gider takibi", "Aylık özet", "Bütçe karşılaştırması"))
CHOICES = tuple(f[0] for f in FORMATS)
OPTIONS = CHOICES + (MONTH,)


def field(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 80 or text.strip() != text or not text.isprintable():
        raise ValueError
    return text


def definition(name, category, audience, choice, theme=None, version=None):
    if theme is None and (choice not in OPTIONS or version is not None):
        raise ValueError
    owner = sub.project_key(name)
    params = dict(name=name, category=field(category), audience=field(audience), choice=choice)
    if theme is not None:
        from .product_registry import select
        product = select(choice, theme, version)
        if (category, audience) != (product.category, product.audience):
            raise ValueError
        params.update(theme=theme, version=product.schema)
    scope = (PREFIX + owner[4:], "brief-v1-" + sha(pack(params)))
    return scope, Task("review.summary", params=params, max_retries=0)


def example(category, audience, choice):
    # Fixed writing prompts only. No inferred demand or user profiling.
    if choice == MONTH:
        return f"{audience} için aylık gelir ve giderleri dengeleme"
    topic = category.casefold()
    if any(word in topic for word in ("bütçe", "finans", "tasarruf")):
        actions = ("giderleri haftalara bölme", "iki harcama planını karşılaştırma",
                   "örnek gelir ve giderleri sınıflandırma")
    elif any(word in topic for word in ("ders", "eğitim", "sınav", "öğren")):
        actions = ("tekrar günlerini belirleme", "iki çalışma yöntemini karşılaştırma",
                   "ilk konu için bir alıştırma çözme")
    else:
        actions = (f"{category} için üç günlük hedef belirleme",
                   f"{category} için iki seçeneği zaman ve emek açısından kıyaslama",
                   f"{category} konusunda ilk uygulamayı adım adım tamamlama")
    return f"{audience} için {actions[CHOICES.index(choice)]}"


def ideas(category, audience, monthly=False):
    lines = ["Çevrimdışı fikirler · Pazar araştırması yapılmadı.",
             "Kategori ve kitle kullanıcı girdisidir. Tüm değerlendirmeler varsayımdır."]
    for title, problem, effort, time, risk, difference, _ in ((MONTH_FORMAT,) if monthly else FORMATS):
        lines.extend(("", f"{category} · {title}", f"Hedef kitle · {audience}",
                      f"Örnek kullanım · {example(category, audience, title)}",
                      f"Problem · {problem}", f"Üretim zorluğu · {effort} · Tahmini süre · {time}",
                      f"Rekabet riski · {risk}", f"Farklılaşma · {difference}"))
    return "\n".join(lines)


def brief(name, category, audience, choice, theme=None, version=None):
    if theme is not None:
        from .product_registry import preview, select
        return (name + "\n" + preview(select(choice, theme, version), theme, audience)).encode()
    title, problem, _, _, _, difference, features = MONTH_FORMAT if choice == MONTH else FORMATS[CHOICES.index(choice)]
    return "\n".join((
        f"Ürün taslağı · {category} / {title}",
        f"Hedef kullanıcı · {audience}",
        f"Açıklama · {example(category, audience, choice)} aracı.",
        f"Varsayılan problem · {problem}. {difference}.",
        "Özellikler · " + " • ".join(features),
        f"MVP · {audience} için tek bir {category} örneğiyle {features[0].lower()} ve "
        f"{features[1].lower()}. Sonraki sürüm · {features[2]}.",
        "Üretim kontrol listesi",
        f"□ {audience} ile ihtiyacı doğrula.",
        f"□ {category} örneğini oluştur ve ilk iki özelliği dene.",
        "□ İçerik haklarını, okunabilirliği ve kişisel veri içermediğini kontrol et.",
        "□ Kullanıcı denemesi yap ve geri bildirimleri işle.",
        "", ideas(category, audience, choice == MONTH))).encode()


def stored(db, child):
    row, = db.execute("""SELECT project,version,params,params_hash FROM tasks
        WHERE id=? AND kind='review.summary' AND length(params)<2048
        AND requires_approval=0 AND retries=0 AND max_retries=0 AND inputs='[]'""", (child,))
    project, version, raw, digest = row
    scope, task = definition(**json.loads(raw))
    if (scope != (project, version) or pack(task.params).decode() != raw
            or sha(pack(task.params)) != digest
            or sha(pack([*scope, task.kind, task.params, [], [], False, 0])) != child):
        raise ValueError
    return scope, task.params


def proof(data):
    return pack({"brief": sha(data), "publication": False, "market_verified": False})


def run(plan):
    from .directorate import status
    if plan.template != TEAM or not status(plan).pending:
        raise PermissionError
    root = sub.workspace()
    with sub.reader(root) as db:
        scope, params = stored(db, plan.child)
    store = ArtifactStore(root, existing_only=True)
    graph = TaskGraph(store, *scope)
    expected = brief(**params)

    def build(inputs, actual):
        if inputs or actual != params:
            raise ValueError
        return Result(expected)

    def check(inputs, actual):
        if actual or inputs != (expected,):
            raise ValueError
        return Result(proof(expected), A.VERIFIED)

    executor = TaskExecutor(graph, {
        "review.summary": Handler(build, "summary_draft", pure=True),
        "validate": Handler(check, "validation_report", pure=True),
    })
    if executor.run(only=plan.child) != 1:
        raise PermissionError
    done = graph.get(plan.child)
    if done.status != S.SUCCEEDED:
        raise ValueError
    validation = graph.add_task(Task("validate", (done.output_id,), max_retries=0), [plan.child])
    if executor.run(only=validation.id) != 1:
        raise PermissionError
    result = graph.get(validation.id)
    if result.status != S.SUCCEEDED:
        raise ValueError
    item = store.get(result.output_id)
    if (item.producer_task_id != result.id or item.inputs != validation.inputs
            or item.kind != "validation_report" or item.content_hash != sha(proof(expected))):
        raise ValueError
    store.decide(item.id, A.VERIFIED)
    return status(plan)


def entry(db, root, child):
    from .board import Entry, LABELS
    from .directorate import _load
    scope, params = stored(db, child)
    parent, = db.execute("SELECT id FROM department_plans WHERE child=? AND template=?", (child, TEAM)).fetchone()
    plan, _ = _load(db, parent)
    if plan.name != params["name"]:
        raise ValueError
    rows = db.execute("""SELECT id,kind,status,updated_at,output_id,inputs,params,params_hash,
        requires_approval,retries,max_retries FROM tasks WHERE project=? AND version=?
        ORDER BY rowid LIMIT 3""", scope).fetchall()
    if not 1 <= len(rows) <= 2 or rows[0][0] != child:
        raise ValueError
    if db.execute("SELECT 1 FROM operator_decisions WHERE project=? AND version=? LIMIT 1", scope).fetchone():
        raise ValueError
    stages = []
    receipt = f'{params["category"]} · {params["audience"]} · {params["choice"]}'
    data = brief(**params)
    for i, row in enumerate(rows):
        ident, kind, state, stamp, output, inputs, raw, digest, gated, retries, limit = row
        datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")
        links = [rows[0][4]] if i else []
        deps = [child] if i else []
        edges = db.execute("SELECT project,version,depends_on FROM task_edges WHERE task_id=? LIMIT 2",
                           (ident,)).fetchall()
        if (kind != ("validate" if i else "review.summary") or gated or retries or limit
                or edges != [(*scope, dep) for dep in deps] or inputs != pack(links).decode()
                or (i and (raw != "{}" or digest != sha(pack({})) or rows[0][2] != "succeeded"
                           or ident != sha(pack([*scope, kind, {}, links, deps, False, 0]))))
                or state == "awaiting_approval" or (state == "succeeded") != bool(output)):
            raise ValueError
        if state == "pending" and db.execute("""SELECT 1 FROM execution_events WHERE task_id=?
                UNION ALL SELECT 1 FROM artifacts WHERE producer=?
                UNION ALL SELECT 1 FROM execution_claims WHERE task_id=? LIMIT 1""",
                (ident, ident, ident)).fetchone():
            raise ValueError
        label = LABELS[state]
        stages.append((TEAM, "Taslak doğrulama" if i else "Fikirler ve ürün taslağı", label))
    if rows[-1][2] == "succeeded":
        if len(rows) == 1:
            label = "Kesildi"
        else:
            for row, output_kind, expected, parents in (
                    (rows[0], "summary_draft", data, []),
                    (rows[1], "validation_report", proof(data), [rows[0][4]])):
                item, _, links, payload = sub.center.artifact(db, root, row[0], output_kind, scope)
                edges = db.execute("SELECT position,parent FROM artifact_inputs WHERE child=? LIMIT 2",
                                   (item,)).fetchall()
                events = db.execute("SELECT attempt,event FROM execution_events WHERE task_id=? ORDER BY seq LIMIT 4",
                                    (row[0],)).fetchall()
                history = ["local_permitted"] + (["verified"] if parents else []) + ["succeeded"]
                if (payload != expected or links != parents or edges != list(enumerate(parents))
                        or events != [(1, event) for event in history]):
                    raise ValueError
            receipt = "Yerel taslak · Bütünlük doğrulandı · Yayın yok\n" + data.decode()
    from .product_spec import eligible
    return Entry(child, plan.name, max(row[3] for row in rows), label, tuple(stages), receipt,
                 product=True, unsupported=not eligible(params))
