export const TRANSLATIONS = {
  en: {
    navIncidents: "Incidents",
    navMap: "Live Map & Shelters",
    navPrepare: "Prepare & Quiz",
    navSos: "Send SOS",
    navSignIn: "Sign In",
    offlineBanner: "Offline mode: SOS pings are queued locally and will sync automatically when online.",
    sosTitle: "Simulate an SOS ping",
    sosButton: "Send SOS",
    imSafeTitle: "Quick Safety Check-in & Citizen Report",
    sheltersTitle: "Nearest Evacuation Shelters",
    alertsTitle: "Active Hazard Alerts (GDACS / USGS / NOAA / SACHET)",
    watchZonesTitle: "My Watch Zones",
    prepareTitle: "Flood Preparedness & Emergency Numbers",
    quizTitle: "Quick Readiness Quiz",
  },
  hi: {
    navIncidents: "घटनाएँ",
    navMap: "लाइव मैप और आश्रय",
    navPrepare: "तैयारी और क्विज़",
    navSos: "SOS भेजें",
    navSignIn: "लॉग इन",
    offlineBanner: "ऑफ़लाइन मोड: SOS संदेश स्थानीय रूप से सहेजे गए हैं और नेटवर्क आते ही सिंक हो जाएँगे।",
    sosTitle: "SOS सिग्नल भेजें",
    sosButton: "SOS भेजें",
    imSafeTitle: "सुरक्षा जांच और नागरिक रिपोर्ट",
    sheltersTitle: "निकटतम राहत आश्रय",
    alertsTitle: "सक्रिय आपदा चेतावनियाँ",
    watchZonesTitle: "मेरे वॉच ज़ोन",
    prepareTitle: "बाढ़ तैयारी और आपातकालीन नंबर",
    quizTitle: "त्वरित तैयारी क्विज़",
  },
  es: {
    navIncidents: "Incidentes",
    navMap: "Mapa y Refugios",
    navPrepare: "Preparación",
    navSos: "Enviar SOS",
    navSignIn: "Iniciar sesión",
    offlineBanner: "Modo sin conexión: los SOS se guardan localmente y se sincronizarán al volver la red.",
    sosTitle: "Simular señal SOS",
    sosButton: "Enviar SOS",
    imSafeTitle: "Confirmación de Seguridad y Reporte Ciudadano",
    sheltersTitle: "Refugios de Evacuación Cercanos",
    alertsTitle: "Alertas Activas de Peligro",
    watchZonesTitle: "Mis Zonas de Vigilancia",
    prepareTitle: "Preparación ante Inundaciones y Emergencias",
    quizTitle: "Cuestionario Rápido de Preparación",
  },
};

export const EMERGENCY_NUMBERS = [
  { region: "India (NDMA / SACHET)", emergency: "112", disaster: "1078 (NDMA)", ambulance: "108" },
  { region: "United States (FEMA)", emergency: "911", disaster: "211 / FEMA", ambulance: "911" },
  { region: "United Kingdom (Met Office)", emergency: "999 / 112", disaster: "Floodline 0345 988 1188", ambulance: "999" },
  { region: "European Union", emergency: "112", disaster: "112", ambulance: "112" },
  { region: "Japan", emergency: "110 / 119", disaster: "171 (Disaster Dial)", ambulance: "119" },
];

export function t(lang, key) {
  return TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || key;
}
