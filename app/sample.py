"""A small hand-written course so a new account has something to try straight away."""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Course, Item, Source, User

TITLE = "Sample: Gluteal region"

SUMMARY = (
    "A short example set on the nerves and muscles of the gluteal region, written by hand to "
    "show how QBank works. Drop in your own lecture to make a real one."
)

OUTLINE = [
    {
        "heading": "Layout of the region",
        "points": [
            "Piriformis is the key landmark: it leaves the pelvis through the greater sciatic foramen.",
            "The superior gluteal nerve and vessels exit above piriformis; everything else exits below it.",
            "The sciatic nerve (L4-S3) exits below piriformis and runs down the posterior thigh.",
            "The pudendal nerve (S2-S4) exits the greater sciatic foramen and re-enters through the lesser.",
        ],
    },
    {
        "heading": "Nerves and what they move",
        "points": [
            "Superior gluteal nerve (L4-S1): gluteus medius, gluteus minimus and tensor fasciae latae.",
            "Inferior gluteal nerve (L5-S2): gluteus maximus only.",
            "Gluteus medius and minimus abduct the hip and hold the pelvis level in single-leg stance.",
            "Gluteus maximus extends the hip from a flexed position: rising from a chair, climbing stairs.",
        ],
    },
    {
        "heading": "Clinical points",
        "points": [
            "Superior gluteal nerve injury gives a Trendelenburg sign: the pelvis drops on the unsupported side.",
            "Intramuscular injections go in the superolateral quadrant of the buttock to avoid the sciatic nerve.",
            "Posterior hip dislocation can injure the sciatic nerve, most often its common fibular division.",
        ],
    },
]

QUESTIONS = [
    {
        "topic": "Trendelenburg sign",
        "figure": {
            "title": "Why the pelvis drops",
            "kind": "flow",
            "highlight": 0,
            "steps": [
                {"label": "Superior gluteal nerve injured", "detail": "Upper buttock, e.g. a misplaced injection"},
                {"label": "Gluteus medius and minimus weak", "detail": "On the injured side"},
                {"label": "Hip can't abduct in stance", "detail": "When standing on the injured leg"},
                {"label": "Pelvis drops on the opposite side", "detail": "Positive Trendelenburg sign"},
            ],
        },
        "difficulty": "medium",
        "stem": (
            "A 34-year-old woman comes to the clinic because of a limp that began two weeks ago, "
            "shortly after she received an intramuscular injection in the upper medial part of her "
            "right buttock. When she stands on her right leg alone, the left side of her pelvis "
            "drops. Sensation over the lower limb is normal and knee and ankle strength are full. "
            "Which of the following nerves was most likely injured?"
        ),
        "answer": 4,
        "choices": [
            ("Inferior gluteal nerve", "It supplies gluteus maximus; injury weakens hip extension, not pelvic stability in stance."),
            ("Obturator nerve", "It supplies the hip adductors and exits through the obturator canal, away from the buttock."),
            ("Pudendal nerve", "It supplies the perineum and has no role in holding the pelvis level."),
            ("Sciatic nerve", "Injury would cause weakness or sensory loss below the knee, which she does not have."),
            ("Superior gluteal nerve", "It supplies gluteus medius and minimus, which hold the pelvis level over the stance leg."),
        ],
        "explanation": (
            "Standing on one leg, **gluteus medius and minimus** of the stance side abduct the hip to "
            "keep the pelvis level. They are supplied by the superior gluteal nerve, which runs in "
            "the upper buttock and is at risk from a misplaced injection. When it is injured, the "
            "pelvis drops on the opposite, unsupported side: a positive Trendelenburg sign."
        ),
    },
    {
        "topic": "Gluteal muscles",
        "difficulty": "easy",
        "stem": (
            "A 58-year-old man has had difficulty climbing stairs and getting up from a chair for six "
            "weeks, since a deep stab wound to the lower part of his right buttock was repaired. "
            "The right buttock looks flattened. When he stands on either leg alone, the pelvis "
            "stays level. Knee flexion and sensation over the leg and foot are normal. Injury to "
            "which of the following nerves best explains these findings?"
        ),
        "answer": 0,
        "choices": [
            ("Inferior gluteal nerve", "It is the only supply to gluteus maximus, the main extensor of the flexed hip."),
            ("Nerve to piriformis", "Piriformis is a small lateral rotator; its loss would not weaken rising from a chair."),
            ("Nerve to quadratus femoris", "It supplies quadratus femoris and the inferior gemellus, minor lateral rotators."),
            ("Sciatic nerve", "Knee flexion and leg sensation are intact, which rules out a sciatic injury."),
            ("Superior gluteal nerve", "The pelvis stays level on single-leg stance, so gluteus medius and minimus work."),
        ],
        "explanation": (
            "Rising from a chair and climbing stairs both need forceful hip extension from a flexed "
            "position, the job of **gluteus maximus**. A flattened buttock shows it has wasted. Its "
            "only nerve is the inferior gluteal nerve. The level pelvis and normal leg findings "
            "place the lesion in this one nerve and spare its neighbours."
        ),
    },
    {
        "topic": "Sciatic nerve",
        "difficulty": "medium",
        "stem": (
            "A 27-year-old man is brought to the emergency department after a head-on car crash in "
            "which his knee struck the dashboard. His right hip is flexed, adducted and medially "
            "rotated, and radiographs show a posterior dislocation of the hip. After reduction he "
            "cannot dorsiflex his right foot and has reduced sensation over the dorsum of the foot. "
            "Plantar flexion is intact. Which of the following structures was most likely injured?"
        ),
        "answer": 1,
        "choices": [
            ("Femoral nerve", "It lies anterior to the hip and supplies knee extension; it is spared in posterior dislocation."),
            ("Common fibular division of the sciatic nerve", "It lies directly behind the hip joint and supplies dorsiflexion and the dorsum of the foot."),
            ("Obturator nerve", "It supplies the adductors and medial thigh skin, neither of which is affected."),
            ("Superior gluteal nerve", "Injury would cause a Trendelenburg gait, not foot drop."),
            ("Tibial division of the sciatic nerve", "It supplies plantar flexion, which is intact here."),
        ],
        "explanation": (
            "The sciatic nerve runs directly behind the hip joint, so a posterior dislocation can "
            "stretch or compress it. Its **common fibular division** is injured more often than the "
            "tibial division. The result is foot drop (lost dorsiflexion) with sensory loss over "
            "the dorsum of the foot, while plantar flexion from the tibial division is kept."
        ),
    },
    {
        "topic": "Intramuscular injection",
        "difficulty": "easy",
        "stem": (
            "A nursing student is about to give a 4-year-old boy an intramuscular injection in the "
            "buttock. Her supervisor stops her and asks her to choose the site that best avoids "
            "injury to the sciatic nerve. Into which part of the buttock should the injection be given?"
        ),
        "answer": 4,
        "choices": [
            ("Centre of the buttock", "The sciatic nerve can lie under the centre of the buttock as it leaves the pelvis."),
            ("Inferolateral quadrant", "The sciatic nerve passes through the lower buttock on its way to the thigh."),
            ("Inferomedial quadrant", "This is where the sciatic nerve runs; it is the most dangerous site."),
            ("Superomedial quadrant", "The superior gluteal vessels and nerve emerge here."),
            ("Superolateral quadrant", "It lies above and lateral to the sciatic nerve and the main gluteal vessels."),
        ],
        "explanation": (
            "The **sciatic nerve** leaves the pelvis below piriformis and runs down through the "
            "inferomedial part of the buttock. The superolateral quadrant holds only muscle "
            "(gluteus medius under the upper edge of gluteus maximus), so it is the safe site."
        ),
    },
    {
        "topic": "Gluteal region layout",
        "difficulty": "medium",
        "stem": (
            "During a posterior approach to the hip, a surgeon retracts gluteus maximus and identifies "
            "piriformis leaving the pelvis through the greater sciatic foramen. One nerve is seen "
            "emerging above the upper border of piriformis. Which nerve is this?"
        ),
        "answer": 4,
        "choices": [
            ("Inferior gluteal nerve", "It leaves below piriformis to enter the deep surface of gluteus maximus."),
            ("Posterior femoral cutaneous nerve", "It leaves below piriformis and runs down the back of the thigh."),
            ("Pudendal nerve", "It leaves below piriformis, then hooks around the ischial spine."),
            ("Sciatic nerve", "It usually leaves below piriformis."),
            ("Superior gluteal nerve", "It is the only nerve that leaves the greater sciatic foramen above piriformis."),
        ],
        "explanation": (
            "**Piriformis** is the landmark of the gluteal region. The superior gluteal nerve and "
            "vessels pass above it; everything else, including the sciatic, inferior gluteal, "
            "pudendal and posterior femoral cutaneous nerves, passes below it."
        ),
    },
    {
        "topic": "Gluteal nerves",
        "figure": {
            "title": "Nerves leaving through the greater sciatic foramen",
            "kind": "table",
            "highlight": 0,
            "columns": ["Nerve", "Relation to piriformis", "Supplies"],
            "rows": [
                ["Superior gluteal", "Above", "Gluteus medius, minimus, tensor fasciae latae"],
                ["Inferior gluteal", "Below", "Gluteus maximus"],
                ["Sciatic", "Below", "Hamstrings and everything below the knee"],
                ["Pudendal", "Below", "Perineum"],
            ],
        },
        "difficulty": "medium",
        "stem": (
            "A 45-year-old woman has a waddling gait after a hip replacement through a lateral approach. "
            "Electromyography shows denervation of gluteus medius and gluteus minimus. Which other "
            "muscle is most likely to be denervated?"
        ),
        "answer": 3,
        "choices": [
            ("Obturator internus", "It has its own nerve from the sacral plexus."),
            ("Piriformis", "It is supplied by its own branches from S1 and S2."),
            ("Quadratus femoris", "It has its own nerve, which also supplies the inferior gemellus."),
            ("Tensor fasciae latae", "It shares the superior gluteal nerve with gluteus medius and minimus."),
            ("Vastus lateralis", "It is part of quadriceps, supplied by the femoral nerve."),
        ],
        "explanation": (
            "The **superior gluteal nerve** supplies three muscles: gluteus medius, gluteus minimus "
            "and tensor fasciae latae. It runs between medius and minimus, where a lateral approach "
            "to the hip can damage it."
        ),
    },
]


def create_sample_course(db: Session, user: User) -> Course:
    course = Course(user_id=user.id, name=TITLE, is_sample=True)
    source = Source(
        course=course,
        title="Gluteal region (example material)",
        text="",
        status="ready",
        week=1,
        summary=SUMMARY,
        outline=OUTLINE,
    )
    for q in QUESTIONS:
        course.items.append(
            Item(
                source=source,
                kind="question",
                topic=q["topic"],
                payload={
                    "stem": q["stem"],
                    "choices": [{"text": t, "why": w} for t, w in q["choices"]],
                    "answer": q["answer"],
                    "explanation": q["explanation"],
                    "difficulty": q["difficulty"],
                    **({"figure": q["figure"]} if "figure" in q else {}),
                },
            )
        )
    db.add(course)
    return course
