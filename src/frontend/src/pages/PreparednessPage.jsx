import React, { useState } from "react";
import { EMERGENCY_NUMBERS, t } from "../i18n.js";

const SHORT_CARDS = [
  {
    phase: "Before Flood",
    bullets: [
      "Save offline maps and keep a charged power bank.",
      "Pack waterproof pouch: ID, medicines, torch, whistle.",
      "Identify your nearest elevated shelter on the Live Map.",
    ],
  },
  {
    phase: "During Flood",
    bullets: [
      "Never walk or drive through moving floodwater (15 cm can sweep you).",
      "Turn off main electricity/gas if water enters the ground floor.",
      "Send one-tap SOS or use 'I am Safe' check-in when on higher ground.",
    ],
  },
  {
    phase: "After Flood",
    bullets: [
      "Boil or chlorinate water before drinking until authorities clear supply.",
      "Avoid downed power lines and structurally damaged walls.",
      "Report blocked roads or hazards in Citizen Reports to help responders.",
    ],
  },
];

const QUIZ = [
  {
    q: "How deep does fast-moving floodwater need to be to knock an adult off their feet?",
    options: ["15 cm (6 inches)", "1 meter (3 feet)", "2 meters (6 feet)"],
    answer: 0,
  },
  {
    q: "If cell data drops during a flood, what should you do in FloodRescue?",
    options: ["Close the browser", "Submit SOS anyway — it queues locally and auto-syncs", "Uninstall the app"],
    answer: 1,
  },
  {
    q: "Which action is safest when floodwater begins entering your home?",
    options: ["Stay in the basement", "Switch off mains power and move to higher ground", "Drive across flooded streets"],
    answer: 1,
  },
];

export default function PreparednessPage({ lang = "en" }) {
  const [answers, setAnswers] = useState({});
  const [submitted, setSubmitted] = useState(false);

  const score = QUIZ.reduce((acc, item, idx) => acc + (answers[idx] === item.answer ? 1 : 0), 0);

  return (
    <div className="triage-layout">
      <div>
        <h1>{t(lang, "prepareTitle")}</h1>
        <p className="muted">
          Short, scannable checklists and localized emergency numbers designed for rapid reading under stress.
        </p>
      </div>

      <div className="prep-grid">
        {SHORT_CARDS.map((card) => (
          <section key={card.phase} className="panel">
            <h2>{card.phase}</h2>
            <ul className="prep-list">
              {card.bullets.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <div className="incident-body" style={{ minHeight: "auto" }}>
        <section className="panel">
          <h2>{t(lang, "quizTitle")}</h2>
          {QUIZ.map((item, idx) => (
            <div key={idx} className="quiz-item">
              <p><strong>{idx + 1}. {item.q}</strong></p>
              {item.options.map((opt, oIdx) => (
                <label key={oIdx} className="quiz-option">
                  <input
                    type="radio"
                    name={`q-${idx}`}
                    checked={answers[idx] === oIdx}
                    onChange={() => { setAnswers((a) => ({ ...a, [idx]: oIdx })); setSubmitted(false); }}
                  />
                  <span>{opt}</span>
                </label>
              ))}
            </div>
          ))}
          <button type="button" className="btn primary" onClick={() => setSubmitted(true)}>
            Check Readiness Score
          </button>
          {submitted && (
            <p className="recommendation" role="status">
              Score: <strong>{score} / {QUIZ.length}</strong>{" "}
              {score === QUIZ.length ? "— Excellent flood readiness!" : "— Review the cards above and try again."}
            </p>
          )}
        </section>

        <section className="panel">
          <h2>Localized Emergency Helplines</h2>
          <table className="triage-table">
            <thead>
              <tr>
                <th>Region</th>
                <th>Emergency</th>
                <th>Disaster / Flood</th>
              </tr>
            </thead>
            <tbody>
              {EMERGENCY_NUMBERS.map((row) => (
                <tr key={row.region}>
                  <td>{row.region}</td>
                  <td className="mono">{row.emergency}</td>
                  <td className="mono">{row.disaster}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
