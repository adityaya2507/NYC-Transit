// Multilingual support (Task 7): English, Spanish and Simplified Chinese.
//
// t("key", {vars}) returns the text in the rider's chosen language. Anything missing
// falls back to English, so a forgotten translation shows English instead of breaking.
// Service alert text written by the MTA stays in English: the MTA only publishes it in English.
//
// Static text in dashboard.html uses data-i18n="key" (or data-i18n-placeholder / data-i18n-aria).

const LANG_KEY = "nyc-transit-lang";
export const DEFAULT_LANG = "en";
export const LANGUAGES = { en: "English", es: "Español", zh: "中文" };
const LOCALES = { en: "en-US", es: "es-US", zh: "zh-CN" };

export const STRINGS = {
  en: {
    "page.lines": "Line Status",
    "page.stations": "Station Status",
    "page.stationsIntro": "Find your station, check accessibility, and see alerts for its lines.",
    "language": "Language",
    "signIn": "Sign in",
    "withGoogle": " with Google",
    "signOut": "Sign out",
    "refresh": "Refresh",
    "updated": "Updated {time}.",
    "checking": "Checking the subway…",
    "yourLines": "Your lines",
    "yourStations": "Your stations",
    "getAlerts": "Get alerts",
    "alertsOn": "Alerts on",
    "mineEmpty": "Open any line and press Save line to keep it here.",
    "stationsEmpty": "Find a station and press Save station to keep it here.",
    "problemsTitle": "What's wrong right now",
    "everyLine": "Every line",
    "onlyProblems": "Only lines with problems",
    "allGood": "Every line has good service right now.",
    "linesHint": "Pick a line to see service alerts and equipment reports.",
    "stationsHint": "Find a station to see its accessibility and service highlights.",
    "footer": "Service alerts and elevator outages come from the MTA's live feeds. Status refreshes every minute.",
    "mtaEnglishNote": "",

    "headline.on": "{status} on ",
    "headline.end": ". ",
    "headline.count": "{n} lines",
    "headline.allGood": "Good service on every line.",
    "headline.restGood": "Good service on the rest.",

    "line.name": "{route} line",
    "line.express": "{route} express",
    "line.GS": "42 St Shuttle",
    "line.FS": "Franklin Av Shuttle",
    "line.H": "Rockaway Park Shuttle",
    "line.SI": "Staten Island Railway",
    "tile.GS": "42 St",
    "tile.FS": "Franklin",
    "tile.H": "Rockaway",
    "line.showDetails": "{name}: {status}. Show details.",
    "line.saved": ", saved",
    "elevatorsOut.one": "{n} elevator out",
    "elevatorsOut.other": "{n} elevators out",

    "save.line": "Save line",
    "saved.line": "Saved line",
    "save.station": "Save station",
    "saved.station": "Saved station",
    "remove": "Remove",
    "removeStation": "Remove {name} from saved stations",

    "alert.fallbackType": "Service change",
    "alert.window": "{start} to {end}",
    "alert.now": "Now",
    "alert.furtherNotice": "further notice",
    "alert.moreDetails": "More details",
    "happeningNow": "Happening now",
    "comingUp": "Coming up",
    "noCurrentAlerts": "No current alerts reported.",
    "noUpcomingAlerts": "No upcoming alerts reported.",
    "loadingAlerts": "Loading alerts…",
    "alertsUnavailable": "Alert information is unavailable.",
    "seeMore": "See more ({n})",
    "seeLess": "See less",

    "access.title": "Accessibility",
    "access.published": "Published station accessibility",
    "access.lineReports": "Equipment reports across this line.",
    "access.current": "Current equipment outages",
    "access.scheduled": "Scheduled equipment outages",
    "access.none": "No matching outages reported.",
    "access.disclaimer": "Live equipment reports are separate from published accessibility. No matching report does not guarantee step-free access.",
    "access.full": "Step-free access is available at this station.",
    "access.partial": "Step-free access is available only for some platforms or directions.",
    "access.no": "This station is not listed as having a step-free route to its platforms.",
    "access.unknown": "Step-free access information is not available for this station.",

    "equip.Elevator": "Elevator",
    "equip.Escalator": "Escalator",
    "equip.location": "Location: {text}",
    "equip.reason": "Reason: {text}",
    "equip.stepFree": "Serves a step-free route",
    "equip.scheduledStart": "Scheduled start: {when}",
    "equip.outSince": "Out since: {when}",
    "equip.wasDue": "Was due back: {when}",
    "equip.estimatedReturn": "Estimated return: {when}",
    "equip.returnUnknown": "Return time unknown",
    "symbol.shuttleBus": "Shuttle bus",

    "station.title": "Find a station",
    "station.name": "Station name",
    "station.line": "Line",
    "station.placeholder": "Try Times Sq or Atlantic",
    "station.allLines": "All lines",
    "station.loading": "Loading stations…",
    "station.retry": "Retry station catalog",
    "station.count.one": "{n} station.",
    "station.count.other": "{n} stations.",
    "station.showing20": " Showing 20; refine your search for more.",
    "station.none": "No stations match your search.",
    "station.loadFailed": "Couldn't load stations ({error}).",
    "station.alertsTitle": "Alerts affecting this station’s lines",
    "station.alertsNote": "These are line-wide alerts and may not affect this specific station.",
    "station.viewLine": "View {name} status",

    "toast.notifyBlocked": "Notifications are blocked, so changes will only show on this page while it's open.",
    "toast.notifyOn": "You'll get an alert when one of your lines changes.",
    "toast.linesChanged": "Your subway lines changed",
    "toast.saveFailed": "Couldn't update your lines: {error}",
    "toast.loadSavedFailed": "Couldn't load your saved lines: {error}",
    "toast.stationSaveFailed": "Couldn't update your stations: {error}",
    "warn.statusFailed": "Couldn't load service status ({error}). Trying again in a minute.",
    "warn.alertsFailed": "Couldn't refresh alerts ({error}).",
    "warn.elevatorsUnavailable": "Elevator outages are unavailable right now.",
  },

  es: {
    "page.lines": "Estado de las líneas",
    "page.stations": "Estado de las estaciones",
    "page.stationsIntro": "Busca tu estación, revisa la accesibilidad y consulta los avisos de sus líneas.",
    "language": "Idioma",
    "signIn": "Iniciar sesión",
    "withGoogle": " con Google",
    "signOut": "Cerrar sesión",
    "refresh": "Actualizar",
    "updated": "Actualizado a las {time}",  // Spanish times already end in "p.m."
    "checking": "Consultando el metro…",
    "yourLines": "Tus líneas",
    "yourStations": "Tus estaciones",
    "getAlerts": "Recibir avisos",
    "alertsOn": "Avisos activados",
    "mineEmpty": "Abre cualquier línea y pulsa Guardar línea para tenerla aquí.",
    "stationsEmpty": "Busca una estación y pulsa Guardar estación para tenerla aquí.",
    "problemsTitle": "Qué está pasando ahora",
    "everyLine": "Todas las líneas",
    "onlyProblems": "Solo líneas con problemas",
    "allGood": "Todas las líneas tienen buen servicio ahora.",
    "linesHint": "Elige una línea para ver avisos de servicio y el estado de ascensores y escaleras.",
    "stationsHint": "Busca una estación para ver su accesibilidad y el estado del servicio.",
    "footer": "Los avisos de servicio y las averías de ascensores vienen de los datos en vivo de la MTA. El estado se actualiza cada minuto.",
    "mtaEnglishNote": "Los avisos de la MTA solo están disponibles en inglés.",

    "headline.on": "{status} en ",
    "headline.end": ". ",
    "headline.count": "{n} líneas",
    "headline.allGood": "Buen servicio en todas las líneas.",
    "headline.restGood": "Buen servicio en el resto.",

    "line.name": "Línea {route}",
    "line.express": "{route} expreso",
    "line.GS": "Shuttle de la calle 42",
    "line.FS": "Shuttle de Franklin Av",
    "line.H": "Shuttle de Rockaway Park",
    "line.SI": "Ferrocarril de Staten Island",
    "tile.GS": "Calle 42",
    "tile.FS": "Franklin",
    "tile.H": "Rockaway",
    "line.showDetails": "{name}: {status}. Ver detalles.",
    "line.saved": ", guardada",
    "elevatorsOut.one": "{n} ascensor fuera de servicio",
    "elevatorsOut.other": "{n} ascensores fuera de servicio",

    "save.line": "Guardar línea",
    "saved.line": "Línea guardada",
    "save.station": "Guardar estación",
    "saved.station": "Estación guardada",
    "remove": "Quitar",
    "removeStation": "Quitar {name} de las estaciones guardadas",

    "alert.fallbackType": "Cambio de servicio",
    "alert.window": "{start} hasta {end}",
    "alert.now": "Ahora",
    "alert.furtherNotice": "nuevo aviso",
    "alert.moreDetails": "Más detalles",
    "happeningNow": "Ahora mismo",
    "comingUp": "Próximamente",
    "noCurrentAlerts": "No hay avisos activos.",
    "noUpcomingAlerts": "No hay avisos próximos.",
    "loadingAlerts": "Cargando avisos…",
    "alertsUnavailable": "La información de avisos no está disponible.",
    "seeMore": "Ver más ({n})",
    "seeLess": "Ver menos",

    "access.title": "Accesibilidad",
    "access.published": "Accesibilidad oficial de la estación",
    "access.lineReports": "Reportes de equipos en toda la línea.",
    "access.current": "Equipos fuera de servicio ahora",
    "access.scheduled": "Cortes de equipos programados",
    "access.none": "No hay cortes reportados.",
    "access.disclaimer": "Los reportes de equipos en vivo son distintos de la accesibilidad oficial. Que no haya reportes no garantiza un acceso sin escalones.",
    "access.full": "Esta estación tiene acceso sin escalones.",
    "access.partial": "El acceso sin escalones solo está disponible en algunos andenes o direcciones.",
    "access.no": "Esta estación no figura con una ruta sin escalones hasta los andenes.",
    "access.unknown": "No hay información de acceso sin escalones para esta estación.",

    "equip.Elevator": "Ascensor",
    "equip.Escalator": "Escalera mecánica",
    "equip.location": "Ubicación: {text}",
    "equip.reason": "Motivo: {text}",
    "equip.stepFree": "Forma parte de una ruta sin escalones",
    "equip.scheduledStart": "Inicio programado: {when}",
    "equip.outSince": "Fuera de servicio desde: {when}",
    "equip.wasDue": "Debía volver: {when}",
    "equip.estimatedReturn": "Regreso estimado: {when}",
    "equip.returnUnknown": "Sin fecha de regreso",
    "symbol.shuttleBus": "Autobús lanzadera",

    "station.title": "Busca una estación",
    "station.name": "Nombre de la estación",
    "station.line": "Línea",
    "station.placeholder": "Prueba Times Sq o Atlantic",
    "station.allLines": "Todas las líneas",
    "station.loading": "Cargando estaciones…",
    "station.retry": "Reintentar",
    "station.count.one": "{n} estación.",
    "station.count.other": "{n} estaciones.",
    "station.showing20": " Se muestran 20; precisa la búsqueda para ver más.",
    "station.none": "Ninguna estación coincide con tu búsqueda.",
    "station.loadFailed": "No se pudieron cargar las estaciones ({error}).",
    "station.alertsTitle": "Avisos de las líneas de esta estación",
    "station.alertsNote": "Son avisos de toda la línea y puede que no afecten a esta estación.",
    "station.viewLine": "Ver el estado de {name}",

    "toast.notifyBlocked": "Las notificaciones están bloqueadas: los cambios solo se verán en esta página mientras esté abierta.",
    "toast.notifyOn": "Te avisaremos cuando cambie una de tus líneas.",
    "toast.linesChanged": "Cambió el estado de tus líneas",
    "toast.saveFailed": "No se pudieron actualizar tus líneas: {error}",
    "toast.loadSavedFailed": "No se pudieron cargar tus líneas guardadas: {error}",
    "toast.stationSaveFailed": "No se pudieron actualizar tus estaciones: {error}",
    "warn.statusFailed": "No se pudo cargar el estado del servicio ({error}). Se volverá a intentar en un minuto.",
    "warn.alertsFailed": "No se pudieron actualizar los avisos ({error}).",
    "warn.elevatorsUnavailable": "La información de ascensores no está disponible ahora.",
  },

  zh: {
    "page.lines": "线路状态",
    "page.stations": "车站状态",
    "page.stationsIntro": "查找车站，查看无障碍信息及其线路的服务通知。",
    "language": "语言",
    "signIn": "登录",
    "withGoogle": "（Google）",
    "signOut": "退出登录",
    "refresh": "刷新",
    "updated": "更新于 {time}。",
    "checking": "正在查询地铁状态…",
    "yourLines": "我的线路",
    "yourStations": "我的车站",
    "getAlerts": "开启提醒",
    "alertsOn": "提醒已开启",
    "mineEmpty": "打开任意线路并点击“保存线路”，即可固定在这里。",
    "stationsEmpty": "查找车站并点击“保存车站”，即可固定在这里。",
    "problemsTitle": "当前问题",
    "everyLine": "所有线路",
    "onlyProblems": "只显示有问题的线路",
    "allGood": "目前所有线路服务正常。",
    "linesHint": "选择一条线路，查看服务通知和电梯、扶梯状态。",
    "stationsHint": "查找车站，查看无障碍信息和服务状态。",
    "footer": "服务通知和电梯故障信息来自 MTA 实时数据。状态每分钟更新一次。",
    "mtaEnglishNote": "MTA 的通知内容仅提供英文。",

    "headline.on": "{status}：",
    "headline.end": "。",
    "headline.count": "{n} 条线路",
    "headline.allGood": "所有线路服务正常。",
    "headline.restGood": "其余线路服务正常。",

    "line.name": "{route} 线",
    "line.express": "{route} 快车",
    "line.GS": "42 街穿梭线",
    "line.FS": "富兰克林大道穿梭线",
    "line.H": "洛克威公园穿梭线",
    "line.SI": "史泰登岛铁路",
    "tile.GS": "42 街",
    "tile.FS": "富兰克林",
    "tile.H": "洛克威",
    "line.showDetails": "{name}：{status}。查看详情。",
    "line.saved": "，已保存",
    "elevatorsOut.one": "{n} 部电梯停用",
    "elevatorsOut.other": "{n} 部电梯停用",

    "save.line": "保存线路",
    "saved.line": "已保存线路",
    "save.station": "保存车站",
    "saved.station": "已保存车站",
    "remove": "移除",
    "removeStation": "从已保存车站中移除 {name}",

    "alert.fallbackType": "服务变更",
    "alert.window": "{start} 至 {end}",
    "alert.now": "现在",
    "alert.furtherNotice": "另行通知",
    "alert.moreDetails": "更多详情",
    "happeningNow": "正在发生",
    "comingUp": "即将发生",
    "noCurrentAlerts": "目前没有通知。",
    "noUpcomingAlerts": "没有即将发生的通知。",
    "loadingAlerts": "正在加载通知…",
    "alertsUnavailable": "无法获取通知信息。",
    "seeMore": "查看更多（{n}）",
    "seeLess": "收起",

    "access.title": "无障碍",
    "access.published": "车站官方无障碍信息",
    "access.lineReports": "本线路的设备报告。",
    "access.current": "当前设备停用",
    "access.scheduled": "计划中的设备停用",
    "access.none": "没有相关停用报告。",
    "access.disclaimer": "实时设备报告与官方无障碍信息是分开的。没有报告并不保证一定有无台阶通道。",
    "access.full": "本站设有无台阶通道。",
    "access.partial": "仅部分站台或方向设有无台阶通道。",
    "access.no": "本站未列出通往站台的无台阶通道。",
    "access.unknown": "本站暂无无台阶通道信息。",

    "equip.Elevator": "电梯",
    "equip.Escalator": "扶梯",
    "equip.location": "位置：{text}",
    "equip.reason": "原因：{text}",
    "equip.stepFree": "属于无台阶通道",
    "equip.scheduledStart": "计划开始：{when}",
    "equip.outSince": "停用开始：{when}",
    "equip.wasDue": "原定恢复：{when}",
    "equip.estimatedReturn": "预计恢复：{when}",
    "equip.returnUnknown": "恢复时间未知",
    "symbol.shuttleBus": "接驳巴士",

    "station.title": "查找车站",
    "station.name": "车站名称",
    "station.line": "线路",
    "station.placeholder": "试试 Times Sq 或 Atlantic",
    "station.allLines": "所有线路",
    "station.loading": "正在加载车站…",
    "station.retry": "重试",
    "station.count.one": "共 {n} 个车站。",
    "station.count.other": "共 {n} 个车站。",
    "station.showing20": "仅显示 20 个；请细化搜索。",
    "station.none": "没有符合搜索条件的车站。",
    "station.loadFailed": "无法加载车站（{error}）。",
    "station.alertsTitle": "本站线路的通知",
    "station.alertsNote": "这些是全线通知，可能不影响本站。",
    "station.viewLine": "查看{name}状态",

    "toast.notifyBlocked": "通知已被屏蔽，变化只会在此页面打开时显示。",
    "toast.notifyOn": "当你的线路状态变化时会提醒你。",
    "toast.linesChanged": "你的地铁线路状态有变化",
    "toast.saveFailed": "无法更新你的线路：{error}",
    "toast.loadSavedFailed": "无法加载已保存的线路：{error}",
    "toast.stationSaveFailed": "无法更新你的车站：{error}",
    "warn.statusFailed": "无法加载服务状态（{error}）。将在一分钟后重试。",
    "warn.alertsFailed": "无法刷新通知（{error}）。",
    "warn.elevatorsUnavailable": "目前无法获取电梯信息。",
  },
};

// Status words as they appear after statusWord() (e.g. "Express to local"). Unknown ones stay English.
export const STATUS_WORDS = {
  es: {
    "Good service": "Buen servicio", "Delays": "Retrasos", "Planned work": "Obras programadas",
    "Express to local": "Expreso a local", "Local to express": "Local a expreso",
    "Station notice": "Aviso de estación", "Part suspended": "Suspensión parcial",
    "Suspended": "Suspendido", "Service change": "Cambio de servicio",
    "Boarding change": "Cambio de andén", "Reduced service": "Servicio reducido",
    "Some delays": "Algunos retrasos", "Severe delays": "Retrasos graves",
    "Stops skipped": "Paradas omitidas", "Reroute": "Desvío", "Trains rerouted": "Trenes desviados",
    "Extra service": "Servicio adicional", "Special schedule": "Horario especial",
    "Slow speeds": "Velocidad reducida", "Multiple changes": "Varios cambios",
    "No scheduled service": "Sin servicio programado",
  },
  zh: {
    "Good service": "服务正常", "Delays": "延误", "Planned work": "计划施工",
    "Express to local": "快车改慢车", "Local to express": "慢车改快车",
    "Station notice": "车站通知", "Part suspended": "部分停运",
    "Suspended": "停运", "Service change": "服务变更",
    "Boarding change": "上车站台变更", "Reduced service": "班次减少",
    "Some delays": "轻微延误", "Severe delays": "严重延误",
    "Stops skipped": "跳站", "Reroute": "改道", "Trains rerouted": "列车改道",
    "Extra service": "加开列车", "Special schedule": "特殊时刻表",
    "Slow speeds": "限速运行", "Multiple changes": "多项变更",
    "No scheduled service": "无定期服务",
  },
};

let current = DEFAULT_LANG;
try {
  const saved = globalThis.localStorage?.getItem(LANG_KEY);
  if (saved && Object.hasOwn(LANGUAGES, saved)) current = saved;
} catch (_) { /* storage blocked: stay in English */ }

export const getLang = () => current;
export const locale = () => LOCALES[current];

export function setLang(code) {
  if (!Object.hasOwn(LANGUAGES, code)) return;
  current = code;
  try { globalThis.localStorage?.setItem(LANG_KEY, code); } catch (_) {}
}

/** Text for `key` in the current language, with {placeholders} filled from `vars`. */
export function t(key, vars = {}) {
  const text = STRINGS[current]?.[key] ?? STRINGS[DEFAULT_LANG][key] ?? key;
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in vars ? String(vars[name]) : match));
}

/** Like t(), but picks "key.one" or "key.other" based on n. */
export function tn(key, n, vars = {}) {
  return t(`${key}.${n === 1 ? "one" : "other"}`, { n, ...vars });
}

/** Translate an English status word like "Delays"; unknown words stay as they are. */
export function tStatus(word) {
  return STATUS_WORDS[current]?.[word] ?? word;
}

/** Fill in every element marked with data-i18n / data-i18n-placeholder / data-i18n-aria. */
export function applyStaticText(root = document) {
  root.documentElement && (root.documentElement.lang = current === "zh" ? "zh-Hans" : current);
  root.querySelectorAll("[data-i18n]").forEach((node) => { node.textContent = t(node.getAttribute("data-i18n")); });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
    node.setAttribute("placeholder", t(node.getAttribute("data-i18n-placeholder")));
  });
  root.querySelectorAll("[data-i18n-aria]").forEach((node) => { node.setAttribute("aria-label", t(node.getAttribute("data-i18n-aria"))); });
}
