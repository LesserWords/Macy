import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import enUS from "./locales/en-US.json";
import ptBR from "./locales/pt-BR.json";

void i18n.use(initReactI18next).init({
  resources: {
    "en-US": { translation: enUS },
    "pt-BR": { translation: ptBR },
  },
  lng: navigator.language.toLowerCase().startsWith("pt") ? "pt-BR" : "en-US",
  fallbackLng: "en-US",
  interpolation: { escapeValue: false },
});

// Screen readers and spell-check read the page language from <html lang> (M18-03 G5).
const syncLang = (lng: string) => document.documentElement.setAttribute("lang", lng);
syncLang(i18n.language);
i18n.on("languageChanged", syncLang);

export default i18n;
