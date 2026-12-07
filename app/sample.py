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

CARDS = [
    ("Which nerve supplies gluteus maximus?", "The **inferior gluteal nerve** (L5-S2).", "Gluteal nerves"),
    (
        "Which three muscles does the superior gluteal nerve supply?",
        "Gluteus medius, gluteus minimus and tensor fasciae latae.",
        "Gluteal nerves",
    ),
    (
        "Which gluteal nerve exits the greater sciatic foramen above piriformis?",
        "The **superior gluteal nerve**; all the others exit below piriformis.",
        "Gluteal region layout",
    ),
    (
        "In a positive Trendelenburg sign, which side of the pelvis drops?",
        "The **unsupported side**, opposite the weak gluteus medius (the lesion is on the stance leg).",
        "Trendelenburg sign",
    ),
    (
        "Why are buttock injections given in the superolateral quadrant?",
        "To avoid the **sciatic nerve**, which runs through the inferomedial part of the buttock.",
        "Intramuscular injection",
    ),
    (
        "What movement is lost when gluteus maximus is paralysed?",
        "Powerful **hip extension from flexion**: rising from a chair and climbing stairs.",
        "Gluteal muscles",
    ),
    (
        "What are the spinal roots of the sciatic nerve?",
        "L4-S3.",
        "Sciatic nerve",
    ),
    (
        "Which division of the sciatic nerve is injured most often in posterior hip dislocation?",
        "The **common fibular (peroneal) division**, giving foot drop.",
        "Sciatic nerve",
    ),
]

QUESTIONS = [
    {
        "topic": "Trendelenburg sign",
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
    for front, back, topic in CARDS:
        course.items.append(Item(source=source, kind="card", topic=topic, payload={"front": front, "back": back}))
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
                },
            )
        )
    db.add(course)
    return course
