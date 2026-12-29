"""Server-side translation catalogue (zh / en / es / ru) for PDF reports and messages."""
from . import ALGORITHM_NAME, ALGORITHM_VERSION

LANGUAGES = ["zh", "en", "es", "ru"]
LANG_NAMES = {"zh": "简体中文", "en": "English", "es": "Español", "ru": "Русский"}
LANG_INDEX = {"zh": 0, "en": 1, "es": 2, "ru": 3}

# key: (zh, en, es, ru)
T = {
    # ---------- general / report chrome ----------
    "app_name": ("AI 智能集装箱装箱规划", "AI Container Loading Planner", "Planificador IA de carga de contenedores", "ИИ-планировщик загрузки контейнеров"),
    "doc_subtitle": ("集装箱装箱方案报告", "Container Loading Plan Report", "Informe del plan de carga del contenedor", "Отчёт о плане загрузки контейнера"),
    "generated_by": ("生成工具", "Generated with", "Generado con", "Создано в"),
    "report_language": ("报告语言", "Report language", "Idioma del informe", "Язык отчёта"),
    "project_name": ("项目名称", "Project", "Proyecto", "Проект"),
    "customer": ("客户", "Customer", "Cliente", "Клиент"),
    "po_number": ("订单 / PO", "Order / PO", "Pedido / PO", "Заказ / PO"),
    "notes": ("备注", "Notes", "Notas", "Примечания"),
    "date": ("日期", "Date", "Fecha", "Дата"),
    "page_of": ("第 {page} / {total} 页", "Page {page} of {total}", "Página {page} de {total}", "Страница {page} из {total}"),
    "container_word": ("集装箱", "Container", "Contenedor", "Контейнер"),
    "container_of": ("集装箱 {i} / {n}", "Container {i} / {n}", "Contenedor {i} / {n}", "Контейнер {i} / {n}"),
    "status_feasible": ("可行", "Feasible", "Viable", "Допустимо"),
    "status_confirm": ("需确认", "Needs confirmation", "Requiere confirmación", "Требует подтверждения"),
    "status_confirmed": ("已确认", "Confirmed", "Confirmado", "Подтверждено"),
    "status_infeasible": ("不可行", "Infeasible", "No viable", "Недопустимо"),
    "feasibility_feasible": ("可行：在已提供数据和已设置约束下，几何尺寸、重量及装载规则检查通过。", "Feasible: geometry, weight and loading-rule checks pass under the data and constraints provided.", "Viable: las comprobaciones geométricas, de peso y de reglas de carga se cumplen con los datos y restricciones indicados.", "Допустимо: проверки геометрии, веса и правил загрузки пройдены при указанных данных и ограничениях."),
    "feasibility_confirm": ("需确认：存在缺失参数、设备数据待核实、承重/绑扎资料不足或其他需专业人员确认的事项。", "Needs confirmation: missing parameters, unverified equipment data, insufficient load/rigging information or other items requiring expert review.", "Requiere confirmación: faltan parámetros, datos del equipo sin verificar, información insuficiente de carga/amarre u otros aspectos que requieren revisión experta.", "Требует подтверждения: отсутствуют параметры, данные оборудования не проверены, недостаточно сведений о нагрузке/креплении или есть иные вопросы для экспертной проверки."),
    "feasibility_confirmed": ("已确认：无明确错误，黄色提示已由用户人工核对确认，提示保留备查；不等同于运输安全认证。", "Confirmed: no hard errors; amber notes were manually reviewed and confirmed by the user and remain listed for reference — not a transport safety certification.", "Confirmado: sin errores graves; los avisos ámbar fueron revisados y confirmados manualmente por el usuario y se mantienen listados como referencia; no es una certificación de seguridad del transporte.", "Подтверждено: явных ошибок нет; жёлтые замечания проверены и подтверждены пользователем вручную и остаются в отчёте для справки; это не сертификация безопасности перевозки."),
    "feasibility_infeasible": ("不可行：存在尺寸越界、门洞无法通过、碰撞、超载或违反已设置装载限制的情况。", "Infeasible: out-of-bounds dimensions, door clearance failure, collision, overload or violation of configured loading constraints.", "No viable: dimensiones fuera de límites, imposibilidad de paso por puerta, colisión, sobrecarga o incumplimiento de restricciones de carga.", "Недопустимо: выход за габариты, невозможность прохода через двери, столкновение, перегруз или нарушение заданных ограничений загрузки."),
    "footer_tagline": ("装箱规划辅助，非运输安全认证", "Loading planning aid only, not a transport safety certification", "Solo ayuda de planificación de carga, no es una certificación de seguridad del transporte", "Только вспомогательное планирование загрузки, не сертификация безопасности перевозки"),
    "report_plan_meta": ("优化目标：{objective} · 装入策略：{strategy} · 算法：{algo} v{ver}", "Objective: {objective} · Strategy: {strategy} · Algorithm: {algo} v{ver}", "Objetivo: {objective} · Estrategia: {strategy} · Algoritmo: {algo} v{ver}", "Цель: {objective} · Стратегия: {strategy} · Алгоритм: {algo} v{ver}"),
    "algorithm": ("算法", "Algorithm", "Algoritmo", "Алгоритм"),

    # ---------- categories / objectives ----------
    "cat_closed": ("封闭柜", "Closed container", "Contenedor cerrado", "Закрытый контейнер"),
    "cat_open_top": ("顶部开口柜", "Open-top container", "Contenedor open top", "Контейнер с открытым верхом"),
    "cat_flat_rack": ("框架平台柜", "Flat-rack platform", "Plataforma flat rack", "Платформа-флэтрек"),
    "cat_road_flatbed": ("公路平板车", "Road flatbed trailer", "Plataforma de carretera", "Автомобильная платформа"),
    "obj_min_containers": ("最少集装箱数量", "Fewest containers", "Menor número de contenedores", "Минимум контейнеров"),
    "obj_min_cost": ("最低总运输成本", "Lowest total freight cost", "Menor coste total de transporte", "Минимальная стоимость перевозки"),
    "obj_max_util": ("最高空间利用率", "Highest space utilization", "Mayor utilización del espacio", "Максимальное использование объёма"),
    "obj_balanced": ("更均衡的重量分布", "More balanced weight distribution", "Distribución de peso más equilibrada", "Более равномерное распределение веса"),
    "obj_easy": ("便于装柜与卸货", "Easier loading and unloading", "Carga y descarga más sencillas", "Удобство погрузки и выгрузки"),
    "strategy_compact": ("紧凑填充", "Compact fill", "Llenado compacto", "Компактное заполнение"),
    "strategy_wide": ("宽度优先", "Width-first fill", "Llenado por anchura", "Заполнение по ширине"),
    "strategy_balanced": ("居中均衡", "Centered balance", "Equilibrio centrado", "Центрированная балансировка"),
    "strategy_mixed": ("混合柜型", "Mixed equipment", "Equipo mixto", "Смешанное оборудование"),
    "strategy_homogeneous": ("单一柜型", "Single equipment type", "Un solo tipo de equipo", "Один тип оборудования"),
    "strategy_easy": ("装卸友好排序", "Loading-friendly ordering", "Orden para carga sencilla", "Удобный порядок погрузки"),

    # ---------- step 3 equipment groups / plan tags ----------
    "cont_group_sea": ("海运柜型", "Sea freight containers", "Contenedores marítimos", "Морские контейнеры"),
    "cont_group_road": ("公路平板车（陆运）", "Road flatbed trailers (land)", "Plataformas de carretera (terrestre)", "Автомобильные платформы (автодоставка)"),
    "cont_group_sea_btn": ("全选海运柜型", "Select all sea containers", "Seleccionar todos los marítimos", "Выбрать все морские"),
    "cont_group_road_btn": ("全选公路平板车", "Select all road flatbeds", "Seleccionar todas las plataformas", "Выбрать все автоплатформы"),
    "cont_group_selected": ("已选 {n} / {total}", "Selected {n} / {total}", "Seleccionados {n} / {total}", "Выбрано {n} / {total}"),
    "cont_group_hint": ("海运柜型与公路平板车按运输方式分组；点击“全选”只选中该组类型（两个全选按钮互斥）。仍可手动跨组混选，请自行评估海陆运输方式混用后果。", "Sea containers and road flatbeds are grouped by transport mode. Clicking “Select all” selects only that group (the two buttons are mutually exclusive). You can still manually mix both groups — please assess the consequences of mixing sea and land transport yourself.", "Los contenedores marítimos y las plataformas de carretera se agrupan por modo de transporte; «Seleccionar todo» solo selecciona ese grupo (los dos botones son excluyentes). Aún puede mezclar ambos grupos manualmente; valore las consecuencias.", "Морские контейнеры и автомобильные платформы сгруппированы по виду транспорта; кнопка «Выбрать все» выбирает только эту группу (кнопки взаимоисключающие). Можно вручную смешивать обе группы — оценивайте последствия сочетания морской и автомобильной доставки."),
    "plan_size_big": ("大", "Large", "Grande", "Большой"),
    "plan_size_medium": ("中", "Medium", "Mediano", "Средний"),
    "plan_size_small": ("小", "Small", "Pequeño", "Малый"),
    "plan_tag_best_util": ("空间利用率最高", "Highest space utilization", "Mayor utilización del espacio", "Наибольшее использование объёма"),
    "plan_tag_fewest": ("最少柜数", "Fewest units", "Menos unidades", "Минимум единиц"),
    "plan_tag_lowest_cost": ("总运费最低", "Lowest total freight", "Menor flete total", "Минимальная стоимость перевозки"),
    "plan_tag_low_util_box": ("第 {idx} 柜利用率偏低（{pct}%），可考虑换小柜或合并", "Unit {idx} utilization is low ({pct}%) — consider a smaller unit or consolidation", "La utilización de la unidad {idx} es baja ({pct}%) — considere una unidad menor o consolidar", "Использование единицы {idx} низкое ({pct}%) — рассмотрите меньшую единицу или объединение"),
    "plan_tag_opt_higher_util": ("可优化：同柜数有更高利用率搭配", "Optimizable: same unit count with higher utilization", "Optimizable: misma cantidad de unidades con mayor utilización", "Можно оптимизировать: при том же числе единиц есть вариант с большим использованием объёма"),
    "plan_tag_opt_fewer_boxes": ("可优化：更少柜数方案利用率不低", "Optimizable: fewer units with equal or better utilization", "Optimizable: menos unidades con utilización igual o mejor", "Можно оптимизировать: меньше единиц при не меньшем использовании объёма"),
    "no_feasible_plans": ("当前所选柜型组合下没有全部装完的可行方案，请调整柜型选择或货物属性后重新优化。", "No feasible plan loads all cargo with the current equipment selection — adjust equipment or cargo settings and re-optimize.", "No hay ningún plan viable que cargue toda la carga con la selección actual; ajuste los equipos o los datos de la carga y vuelva a optimizar.", "При текущем выборе оборудования нет допустимого плана, вмещающего весь груз — измените выбор оборудования или параметры груза и повторите расчёт."),
    "sample_project_name": ("示例项目 · PO 24402 + PO 24478", "Sample project · PO 24402 + PO 24478", "Proyecto de ejemplo · PO 24402 + PO 24478", "Пример проекта · PO 24402 + PO 24478"),
    "punct_colon": ("：", ":", ":", ":"),
    "cont_add_custom_sea": ("＋ 自定义海运柜型", "＋ Custom sea container", "＋ Contenedor marítimo personalizado", "＋ Свой морской контейнер"),
    "cont_add_custom_road": ("＋ 自定义平板车", "＋ Custom road flatbed", "＋ Plataforma de carretera personalizada", "＋ Своя автоплатформа"),
    "custom_badge": ("自定义", "Custom", "Personalizado", "Пользовательский"),
    "custom_container_title": ("新增自定义柜型 / 车型", "Add custom equipment / vehicle", "Añadir equipo / vehículo personalizado", "Добавить своё оборудование / транспорт"),
    "custom_name_ph": ("例如：20GP 加高柜 / 13m 平板车", "e.g. 20GP high-cube / 13m flatbed", "p. ej. 20GP high-cube / plataforma 13 m", "например, 20GP High Cube / 13-м платформа"),
    "err_invalid_container": ("请填写有效的柜型名称以及大于 0 的长、宽、高", "Enter a valid equipment name and length, width and height greater than 0", "Introduzca un nombre de equipo válido y largo, ancho y alto mayores que 0", "Укажите корректное название оборудования и длину, ширину и высоту больше 0"),
    "custom_deleted": ("自定义柜型已删除", "Custom equipment deleted", "Equipo personalizado eliminado", "Пользовательское оборудование удалено"),
    "confirm_delete_custom_container": ("确定删除自定义柜型「{name}」吗？使用该柜型的方案将失效。", "Delete custom equipment “{name}”? Plans using it will be invalidated.", "¿Eliminar el equipo personalizado «{name}»? Los planes que lo usan quedarán invalidados.", "Удалить пользовательское оборудование «{name}»? Планы с его использованием будут сброшены."),
    "diag_title": ("不能用的柜型 / 车型", "Unusable equipment / vehicles", "Equipos / vehículos no utilizables", "Непригодное оборудование / транспорт"),
    "diag_size": ("货物尺寸超出该柜型/车型的内部尺寸或平台包络", "Cargo dimensions exceed the internal dimensions or platform envelope of this equipment", "Las dimensiones de la carga superan las dimensiones interiores o la envolvente de la plataforma de este equipo", "Размеры груза превышают внутренние габариты или контур платформы этого оборудования"),
    "diag_door": ("货物在允许姿态下无法通过门洞", "Cargo cannot pass the door opening in any allowed posture", "La carga no puede pasar por la abertura de la puerta en ninguna postura permitida", "Груз не проходит в дверной проём ни в одном допустимом положении"),
    "diag_weight": ("单件毛重超过可用载重上限", "Unit gross weight exceeds the usable payload limit", "El peso bruto unitario supera el límite de carga útil", "Вес брутто места превышает доступный предел полезной нагрузки"),
    "diag_orientation": ("货物朝向/旋转约束冲突，无可用姿态", "Conflicting orientation/rotation constraints — no valid posture", "Restricciones de orientación/rotación en conflicto: sin postura válida", "Противоречивые ограничения ориентации/поворота — допустимых положений нет"),
    "diag_involved_packages": ("涉及货物：{pkgs}", "Affected cargo: {pkgs}", "Carga afectada: {pkgs}", "Затронутые места: {pkgs}"),
    "diag_more_packages": ("等共 {n} 件", "and {n} in total", "y {n} en total", "и всего {n} мест"),

    # ---------- equipment metadata (localized defaults shown on candidate cards / edit modal) ----------
    "container_name_13_6M_FB": ("13.6m 平板半挂车", "13.6m Flatbed Semi-trailer", "Semirremolque plataforma 13,6 m", "13,6-м полуприцеп-платформа"),
    "container_name_12_5M_FB": ("12.5m 平板半挂车", "12.5m Flatbed Semi-trailer", "Semirremolque plataforma 12,5 m", "12,5-м полуприцеп-платформа"),
    "container_name_17_5M_FB": ("17.5m 低平板半挂车", "17.5m Low-bed Semi-trailer", "Semirremolque de cama baja 17,5 m", "17,5-м низкорамный полуприцеп"),
    "container_name_9_6M_FB": ("9.6m 平板货车", "9.6m Flatbed Truck", "Camión plataforma 9,6 m", "9,6-м бортовой грузовик с платформой"),
    "container_name_6_2M_FB": ("6.2m 平板货车", "6.2m Flatbed Truck", "Camión plataforma 6,2 m", "6,2-м бортовой грузовик с платформой"),
    "container_structure_note_20GP": ("封闭柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。", "Closed container: internal dimensions and door opening are checked; cargo must pass through the door in an allowed posture and reach its final position.", "Contenedor cerrado: se comprueban las dimensiones interiores y la abertura de la puerta; la carga debe pasar por la puerta en una postura permitida hasta su posición final.", "Закрытый контейнер: проверяются внутренние размеры и дверной проём; груз должен пройти через дверь в допустимом положении и занять конечное место."),
    "container_structure_note_40GP": ("封闭柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。", "Closed container: internal dimensions and door opening are checked; cargo must pass through the door in an allowed posture and reach its final position.", "Contenedor cerrado: se comprueban las dimensiones interiores y la abertura de la puerta; la carga debe pasar por la puerta en una postura permitida hasta su posición final.", "Закрытый контейнер: проверяются внутренние размеры и дверной проём; груз должен пройти через дверь в допустимом положении и занять конечное место."),
    "container_structure_note_40HQ": ("封闭高柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。", "Closed high-cube container: internal dimensions and door opening are checked; cargo must pass through the door in an allowed posture and reach its final position.", "Contenedor cerrado high-cube: se comprueban las dimensiones interiores y la abertura de la puerta; la carga debe pasar por la puerta en una postura permitida hasta su posición final.", "Закрытый контейнер High Cube: проверяются внутренние размеры и дверной проём; груз должен пройти через дверь в допустимом положении и занять конечное место."),
    "container_structure_note_40OT": ("顶部开口柜：顶部开口尺寸约 12032 × 2352 mm，可吊装入柜；本软件按内部尺寸建立包络模型，不模拟吊装作业、超高/超宽超限及绑扎。", "Open-top container: roof opening approx. 12032 × 2352 mm, top-loadable by crane; this software models the internal envelope and does not simulate crane handling, over-height/over-width limits or lashing.", "Contenedor open top: abertura superior aprox. 12032 × 2352 mm, cargable por grúa; el software modela la envolvente interior y no simula la manipulación con grúa, límites de sobrealtura/sobreanchura ni amarres.", "Контейнер с открытым верхом: верхний проём ок. 12032 × 2352 мм, возможна загрузка краном; программа моделирует внутренний контур и не учитывает крановые операции, ограничения по высоте/ширине и крепление."),
    "container_structure_note_40FR": ("框架平台柜：开放式平台 + 角柱，无侧壁与顶壁；平台有效区域 12192 × 2438 mm。本软件以可编辑的模型包络高度（默认 2698 mm）限制堆码，未校验超限尺寸、绑扎、角柱结构及船公司接载条件。", "Flat-rack platform: open platform with corner posts, no side or top walls; usable platform area 12192 × 2438 mm. Stacking is limited by the editable model height (default 2698 mm); out-of-gauge dimensions, lashing, corner-post structure and carrier acceptance are not verified.", "Plataforma flat rack: plataforma abierta con postes de esquina, sin paredes laterales ni techo; área útil 12192 × 2438 mm. El apilado se limita por la altura editable del modelo (2698 mm por defecto); no se verifican sobredimensionado, amarres, estructura de postes ni aceptación del transportista.", "Платформа-флэтрек: открытая платформа с угловыми стойками без боковых стен и крыши; полезная площадь 12192 × 2438 мм. Штабелирование ограничено редактируемой высотой модели (по умолчанию 2698 мм); негабарит, крепление, угловые стойки и условия приёма перевозчиком не проверяются."),
    "container_structure_note_45HQ": ("45 尺高柜：设备及航线可用性因船公司而异，且不同承运人参数差异较大，订舱前须确认。", "45ft high-cube container: equipment and trade-lane availability varies by carrier, and parameters differ significantly between carriers — confirm before booking.", "Contenedor high-cube de 45 pies: la disponibilidad de equipos y rutas varía según el transportista y los parámetros difieren mucho entre transportistas; confirme antes de reservar.", "45-футовый контейнер High Cube: наличие оборудования и направлений зависит от перевозчика, а параметры существенно различаются — уточните перед бронированием."),
    "container_structure_note_13_6M_FB": ("国际公路平板半挂车（欧标常用 13.6 m）：开放式平板，无侧壁/顶壁/柜门；按平台有效装载尺寸与模型高度上限（参考总高 4.0 m − 板面高度）校验。装车前须确认道路限高/限重、超限许可、绑扎固定及轴荷分配。", "International road flatbed semi-trailer (common EU 13.6 m): open platform with no side walls, roof or doors; checked against the usable platform dimensions and model height limit (reference total height 4.0 m minus deck height). Before loading, confirm road height/weight limits, out-of-gauge permits, lashing and axle-load distribution.", "Semirremolque plataforma internacional (13,6 m habitual en la UE): plataforma abierta sin paredes laterales, techo ni puertas; se comprueban las dimensiones útiles de la plataforma y el límite de altura del modelo (altura total de referencia 4,0 m menos altura de la plataforma). Antes de cargar, confirme límites de altura/peso por carretera, permisos de sobredimensionado, amarres y reparto de carga por eje.", "Международный автомобильный полуприцеп-платформа (стандарт ЕС 13,6 м): открытая платформа без боковых стен, крыши и дверей; проверяются полезные размеры платформы и ограничение высоты модели (справочная общая высота 4,0 м минус высота настила). Перед погрузкой подтвердите дорожные ограничения по высоте/массе, разрешения на негабарит, крепление и распределение нагрузки по осям."),
    "container_structure_note_12_5M_FB": ("国际公路平板半挂车（约 40 尺常见平板）：开放式平板，无侧壁/顶壁/柜门；仅按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、超限许可、绑扎固定及轴荷分配。", "International road flatbed semi-trailer (common ~40 ft flatbed): open platform with no side walls, roof or doors; checked only against the usable platform dimensions and model height limit. Before loading, confirm road height/weight limits, out-of-gauge permits, lashing and axle-load distribution.", "Semirremolque plataforma internacional (plataforma habitual de ~40 pies): plataforma abierta sin paredes laterales, techo ni puertas; solo se comprueban las dimensiones útiles de la plataforma y el límite de altura del modelo. Antes de cargar, confirme límites de altura/peso por carretera, permisos de sobredimensionado, amarres y reparto de carga por eje.", "Международный автомобильный полуприцеп-платформа (распространённая платформа ~40 футов): открытая платформа без боковых стен, крыши и дверей; проверяются только полезные размеры платформы и ограничение высоты модели. Перед погрузкой подтвердите дорожные ограничения по высоте/массе, разрешения на негабарит, крепление и распределение нагрузки по осям."),
    "container_structure_note_17_5M_FB": ("17.5 m 低平板半挂车（大件/长途公路运输常用）：低板面、开放式平台；宽度 2800 mm、模型高度 2800 mm 为参考包络，超宽/超高及轴荷须按途经国家道路法规办理许可并确认绑扎方案。", "17.5 m low-bed semi-trailer (common for heavy/long-haul road transport): low deck, open platform; width 2800 mm and model height 2800 mm are reference envelopes. Out-of-gauge dimensions and axle loads require permits under the road regulations of each country, and lashing must be confirmed.", "Semirremolque de cama baja de 17,5 m (habitual para transporte pesado/largo por carretera): cama baja y plataforma abierta; anchura 2800 mm y altura de modelo 2800 mm como envolventes de referencia. El sobredimensionado y las cargas por eje requieren permisos según la normativa vial de cada país; confirme el plan de amarres.", "17,5-м низкорамный полуприцеп (часто используется для тяжеловесных и дальних автоперевозок): низкий настил, открытая платформа; ширина 2800 мм и высота модели 2800 мм — справочный контур. Негабарит и осевые нагрузки требуют разрешений по дорожным правилам стран маршрута; подтвердите схему крепления."),
    "container_structure_note_9_6M_FB": ("9.6 m 平板载货车（三轴/四轴刚性车常见尺寸）：开放式平板，无侧壁/顶壁/柜门；按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、绑扎固定及轴荷分配。", "9.6 m flatbed truck (common three/four-axle rigid truck): open platform with no side walls, roof or doors; checked against the usable platform dimensions and model height limit. Before loading, confirm road height/weight limits, lashing and axle-load distribution.", "Camión plataforma de 9,6 m (tamaño habitual de camión rígido de tres/cuatro ejes): plataforma abierta sin paredes laterales, techo ni puertas; se comprueban las dimensiones útiles de la plataforma y el límite de altura del modelo. Antes de cargar, confirme límites de altura/peso por carretera, amarres y reparto de carga por eje.", "9,6-м бортовой грузовик с платформой (распространённый трёх-/четырёхосный жёсткий грузовик): открытая платформа без боковых стен, крыши и дверей; проверяются полезные размеры платформы и ограничение высоты модели. Перед погрузкой подтвердите дорожные ограничения по высоте/массе, крепление и распределение нагрузки по осям."),
    "container_structure_note_6_2M_FB": ("6.2 m 中轻型平板载货车：开放式平板，无侧壁/顶壁/柜门；仅按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、绑扎固定及轴荷分配。", "6.2 m light/medium flatbed truck: open platform with no side walls, roof or doors; checked only against the usable platform dimensions and model height limit. Before loading, confirm road height/weight limits, lashing and axle-load distribution.", "Camión plataforma ligero/mediano de 6,2 m: plataforma abierta sin paredes laterales, techo ni puertas; solo se comprueban las dimensiones útiles de la plataforma y el límite de altura del modelo. Antes de cargar, confirme límites de altura/peso por carretera, amarres y reparto de carga por eje.", "6,2-м лёгкий/средний бортовой грузовик с платформой: открытая платформа без боковых стен, крыши и дверей; проверяются только полезные размеры платформы и ограничение высоты модели. Перед погрузкой подтвердите дорожные ограничения по высоте/массе, крепление и распределение нагрузки по осям."),
    "container_source_20GP": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_40GP": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_40HQ": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_40OT": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_40FR": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_45HQ": ("ISO 668 / 常见船公司公开参数（参考值）", "ISO 668 / public reference values from common carriers", "ISO 668 / valores de referencia públicos de transportistas habituales", "ISO 668 / общедоступные справочные данные основных перевозчиков"),
    "container_source_13_6M_FB": ("国际公路运输平板半挂车常见公开参数（参考值）", "Common public reference values for international road flatbed semi-trailers", "Valores de referencia públicos habituales para semirremolques plataforma de carretera internacionales", "Распространённые общедоступные справочные данные международных автомобильных полуприцепов-платформ"),
    "container_source_12_5M_FB": ("国际公路运输平板半挂车常见公开参数（参考值）", "Common public reference values for international road flatbed semi-trailers", "Valores de referencia públicos habituales para semirremolques plataforma de carretera internacionales", "Распространённые общедоступные справочные данные международных автомобильных полуприцепов-платформ"),
    "container_source_17_5M_FB": ("国际公路运输低平板半挂车常见公开参数（参考值）", "Common public reference values for international low-bed road semi-trailers", "Valores de referencia públicos habituales para semirremolques de cama baja internacionales", "Распространённые общедоступные справочные данные международных низкорамных полуприцепов"),
    "container_source_9_6M_FB": ("国际公路运输平板载货车常见公开参数（参考值）", "Common public reference values for international road flatbed trucks", "Valores de referencia públicos habituales para camiones plataforma de carretera internacionales", "Распространённые общедоступные справочные данные международных бортовых грузовиков с платформой"),
    "container_source_6_2M_FB": ("国际公路运输平板载货车常见公开参数（参考值）", "Common public reference values for international road flatbed trucks", "Valores de referencia públicos habituales para camiones plataforma de carretera internacionales", "Распространённые общедоступные справочные данные международных бортовых грузовиков с платформой"),

    # ---------- API error messages ----------
    "err_invalid_json": ("请求数据格式错误", "Invalid request data", "Datos de solicitud no válidos", "Некорректные данные запроса"),
    "err_file_too_large": ("文件超过 30 MB 限制", "File exceeds the 30 MB limit", "El archivo supera el límite de 30 MB", "Файл превышает лимит 30 МБ"),
    "err_unsupported_file": ("不支持的文件格式", "Unsupported file format", "Formato de archivo no compatible", "Неподдерживаемый формат файла"),
    "err_project_not_found": ("项目不存在或已被删除", "Project not found or deleted", "Proyecto no encontrado o eliminado", "Проект не найден или удалён"),
    "err_plan_not_found": ("方案不存在", "Plan not found", "Plan no encontrado", "План не найден"),
    "err_version_not_found": ("版本不存在", "Version not found", "Versión no encontrada", "Версия не найдена"),
    "err_invalid_version": ("版本数据无效", "Invalid version data", "Datos de versión no válidos", "Недопустимые данные версии"),
    "err_no_auto_snapshot": ("没有可用的自动方案快照", "No automatic plan snapshot available", "No hay instantánea automática del plan disponible", "Нет доступного снимка автоматического плана"),
    "err_not_confirmable": ("当前状态无法人工确认", "Current state cannot be manually confirmed", "El estado actual no se puede confirmar manualmente", "Текущее состояние нельзя подтвердить вручную"),
    "err_container_index_invalid": ("柜序号无效", "Invalid container index", "Índice de contenedor no válido", "Недопустимый индекс контейнера"),
    "err_container_index_out_of_range": ("柜序号超出范围", "Container index out of range", "Índice de contenedor fuera de rango", "Индекс контейнера вне диапазона"),
    "err_logo_not_found": ("Logo 不存在", "Logo not found", "Logotipo no encontrado", "Логотип не найден"),
    "err_sample_unavailable": ("示例文件不可用", "Sample file not available", "Archivo de ejemplo no disponible", "Образец файла недоступен"),
    "err_duplicate_failed": ("复制失败", "Duplicate failed", "Error al duplicar", "Не удалось создать копию"),
    "err_parse_failed": ("文件解析失败：{detail}", "File parsing failed: {detail}", "Error al analizar el archivo: {detail}", "Ошибка разбора файла: {detail}"),
    "err_pdf_failed": ("PDF 生成失败：{detail}", "PDF generation failed: {detail}", "Error al generar el PDF: {detail}", "Ошибка создания PDF: {detail}"),
    "err_export_failed": ("导出失败：{detail}", "Export failed: {detail}", "Error al exportar: {detail}", "Ошибка экспорта: {detail}"),
    "err_server_error": ("服务器内部错误：{detail}", "Server error: {detail}", "Error del servidor: {detail}", "Ошибка сервера: {detail}"),

    # ---------- summary cards ----------
    "sec_summary_title": ("装载摘要", "Loading Summary", "Resumen de carga", "Сводка загрузки"),
    "dims_label": ("内部尺寸 (长 × 宽 × 高)", "Internal dimensions (L × W × H)", "Dimensiones interiores (L × A × Al)", "Внутренние размеры (Д × Ш × В)"),
    "volume_ref": ("设备参考容积", "Reference capacity", "Capacidad de referencia", "Справочный объём"),
    "volume_util": ("体积利用率", "Volume utilization", "Utilización del volumen", "Использование объёма"),
    "cargo_volume": ("货物外包装体积", "Cargo package volume", "Volumen de bultos", "Объём грузовых мест"),
    "cargo_weight": ("货物总毛重", "Cargo gross weight", "Peso bruto total de la carga", "Общий вес брутто груза"),
    "payload_limit": ("可用载重上限", "Usable payload limit", "Límite de carga útil", "Доступный предел полезной нагрузки"),
    "weight_util": ("载重利用率", "Weight utilization", "Utilización de la carga útil", "Использование полезной нагрузки"),
    "remaining_payload": ("剩余载重", "Remaining payload", "Carga útil restante", "Остаток полезной нагрузки"),
    "remaining_length": ("剩余长度", "Remaining length", "Longitud restante", "Остаток длины"),
    "remaining_width": ("最大剩余宽度", "Max remaining width", "Anchura restante máx.", "Макс. остаток ширины"),
    "remaining_height": ("最大剩余高度", "Max remaining height", "Altura restante máx.", "Макс. остаток высоты"),
    "remaining_space_vol": ("理论剩余容积", "Theoretical free volume", "Volumen libre teórico", "Теоретический свободный объём"),
    "cg_label": ("重心位置 (X / Y / Z)", "Center of gravity (X / Y / Z)", "Centro de gravedad (X / Y / Z)", "Центр тяжести (X / Y / Z)"),
    "weight_dist": ("重量分布 (前/后 · 左/右)", "Weight split (front/rear · left/right)", "Reparto de peso (delante/detrás · izq./der.)", "Распределение веса (спереди/сзади · слева/справа)"),
    "loaded_pcs": ("已装件数", "Loaded packages", "Bultos cargados", "Загружено мест"),
    "unit_pcs": ("件", "pcs", "bultos", "мест"),
    "unit_mm": ("mm", "mm", "mm", "мм"),
    "unit_m": ("m", "m", "m", "м"),
    "unit_kg": ("kg", "kg", "kg", "кг"),
    "unit_m3": ("m³", "m³", "m³", "м³"),
    "card_note_volume": ("货物外包装体积 ÷ 设备参考容积；不等同于可继续装载空间", "Package volume ÷ equipment reference capacity; not the same as remaining usable space", "Volumen de bultos ÷ capacidad de referencia; no equivale al espacio aún aprovechable", "Объём мест ÷ справочный объём; не равно оставшемуся полезному пространству"),
    "card_note_remaining": ("各方向最大余量，不代表同一连续空余长方体", "Maximum residual per axis; not a single contiguous empty cuboid", "Máximo residual por eje; no es un paralelepípedo vacío contiguo", "Максимальный остаток по каждой оси, а не единый свободный параллелепипед"),
    "card_note_weight": ("载重上限取 Payload 与 (最大总重 − 自重) 的较小值", "Limit = min(Payload, Max gross − Tare)", "Límite = mín.(carga útil, peso bruto máx. − tara)", "Предел = мин.(полезная нагрузка, макс. брутто − тара)"),
    "card_note_cg": ("基于所提供毛重计算；地板承载与绑扎需另行确认", "Based on provided gross weights; floor strength and lashing need separate confirmation", "Calculado con los pesos brutos indicados; resistencia del piso y amarre requieren confirmación aparte", "Расчёт по указанным весам брутто; прочность пола и крепление требуют отдельного подтверждения"),
    "card_note_pcs": ("仅统计当前集装箱内的货物", "Counts cargo in this container only", "Solo cuenta la carga de este contenedor", "Учитываются только грузы этого контейнера"),

    # ---------- table ----------
    "table_title": ("货物明细", "Cargo Details", "Detalle de la carga", "Детали груза"),
    "col_item": ("品名 / 货物", "Item Name / Description", "Descripción de la carga", "Наименование груза"),
    "col_count": ("件数", "Count", "Cantidad", "Кол-во"),
    "col_length": ("长(mm)", "Length (mm)", "Largo (mm)", "Длина (мм)"),
    "col_width": ("宽(mm)", "Width (mm)", "Ancho (mm)", "Ширина (мм)"),
    "col_height": ("高(mm)", "Height (mm)", "Alto (mm)", "Высота (мм)"),
    "col_weight": ("毛重(kg)", "Weight (kg)", "Peso (kg)", "Вес (кг)"),
    "col_restrictions": ("装载限制", "Restrictions", "Restricciones", "Ограничения"),
    "group_subtotal": ("小计", "Subtotal", "Subtotal", "Подытог"),
    "grand_total": ("合计", "Total", "Total", "Итого"),
    "table_unit_note": ("尺寸单位：mm · 重量单位：kg · 体积单位：m³ · 货物颜色与 3D 视图一致", "Dimensions: mm · Weight: kg · Volume: m³ · Cargo colours match the 3D views", "Dimensiones: mm · Peso: kg · Volumen: m³ · Los colores coinciden con las vistas 3D", "Размеры: мм · Вес: кг · Объём: м³ · Цвета совпадают с 3D-видами"),
    "group_label": ("组别", "Group", "Grupo", "Группа"),
    "top_load_unknown_short": ("承重待确认", "load TBC", "carga s/conf.", "нагр. уточн."),

    # ---------- restrictions / legend ----------
    "legend_title": ("装载限制图例", "Loading Restriction Legend", "Leyenda de restricciones de carga", "Легенда ограничений загрузки"),
    "legend_up": ("必须朝上（原始顶面朝上）", "This side up (original top face up)", "Este lado hacia arriba (cara superior original arriba)", "Верх вверх (исходная верхняя грань сверху)"),
    "legend_any_up": ("允许任意面朝上（允许翻转）", "Any face up allowed (flipping allowed)", "Cualquier cara hacia arriba (volteo permitido)", "Любая грань вверх (кантование разрешено)"),
    "legend_bottom_down": ("底面朝下", "Bottom face down", "Base hacia abajo", "Основание вниз"),
    "legend_keep_floor": ("必须底面贴地", "Must sit on the floor", "Debe apoyarse en el piso", "Только на полу"),
    "legend_rot": ("允许水平旋转 {angles}°", "Horizontal rotation allowed: {angles}°", "Rotación horizontal permitida: {angles}°", "Разрешён поворот по горизонтали: {angles}°"),
    "legend_no_rot": ("禁止水平旋转", "No horizontal rotation", "Sin rotación horizontal", "Поворот по горизонтали запрещён"),
    "legend_flip_allowed": ("允许翻转", "Flipping allowed", "Volteo permitido", "Кантование разрешено"),
    "legend_no_flip": ("禁止翻转", "No flipping", "Volteo prohibido", "Кантование запрещено"),
    "legend_tilt_allowed": ("允许倾斜", "Tilting allowed", "Inclinación permitida", "Наклон разрешён"),
    "legend_no_tilt": ("禁止倾斜", "No tilting", "Inclinación prohibida", "Наклон запрещён"),
    "legend_stackable": ("可被压叠（堆垛上限 {layers} 层）", "Can support cargo above (stack up to {layers} layers)", "Puede soportar carga encima (máx. {layers} capas)", "Допускает груз сверху (до {layers} ярусов)"),
    "legend_nostack": ("不可叠放（不得在顶部压货）", "Not stackable (no cargo on top)", "No apilable (nada encima)", "Штабелирование запрещено (ничего сверху)"),
    "legend_same_type": ("仅同类叠放（仅可与同一品名、尺寸的货物上下叠放）", "Same-type stacking only (may only stack with cargo of the same description and dimensions)", "Solo apilado entre carga igual (solo con carga de la misma descripción y dimensiones)", "Только однотипное штабелирование (только с грузом того же наименования и размеров)"),
    "legend_topload": ("顶部最大承重 {load} kg", "Max top load {load} kg", "Carga superior máx. {load} kg", "Макс. нагрузка сверху {load} кг"),
    "legend_topload_unknown": ("顶部承重资料不足，需确认", "Top load capacity not provided — confirmation required", "Capacidad de carga superior no indicada: requiere confirmación", "Грузоподъёмность сверху не указана — требуется подтверждение"),
    "legend_fragile": ("易碎品", "Fragile", "Frágil", "Хрупкий груз"),
    "legend_gap": ("需预留安全间隙 {gap} mm", "Safety gap required: {gap} mm", "Holgura de seguridad requerida: {gap} mm", "Требуется безопасный зазор: {gap} мм"),
    "legend_nocontact": ("禁止与其他货物接触", "Do not touch other cargo", "No debe tocar otra carga", "Контакт с другими грузами запрещён"),

    # ---------- views ----------
    "ortho_title": ("正投影视图", "Orthographic Views", "Vistas ortográficas", "Ортогональные проекции"),
    "ortho_sub": ("同一最终确认 3D 模型 · 左 / 右 / 前 / 后视图", "Same final confirmed 3D model · Left / Right / Front / Rear", "Mismo modelo 3D final · vistas izquierda / derecha / frontal / trasera", "Одна итоговая 3D-модель · виды слева / справа / спереди / сзади"),
    "views3d_title": ("3D 装载布局", "3D Loading Layout", "Disposición de carga 3D", "3D-схема загрузки"),
    "views3d_sub": ("两个不同角度的大幅等轴测视图与顶视图，均来自同一最终确认模型", "Two large isometric views from different angles plus a top view, all from the same final confirmed model", "Dos vistas isométricas grandes desde ángulos distintos y vista superior, del mismo modelo final confirmado", "Два крупных изометрических вида с разных ракурсов и вид сверху из одной итоговой модели"),
    "view_left": ("左侧视图", "Left Side", "Lado izquierdo", "Вид слева"),
    "view_right": ("右侧视图", "Right Side", "Lado derecho", "Вид справа"),
    "view_front": ("前视图（封闭端）", "Front View (closed end)", "Vista frontal (extremo cerrado)", "Вид спереди (закрытый торец)"),
    "view_back": ("后视图（柜门端）", "Rear View (door end)", "Vista trasera (extremo de puerta)", "Вид сзади (дверной торец)"),
    "view_front_road": ("前视图（车头端）", "Front View (head end)", "Vista frontal (extremo delantero)", "Вид спереди (передняя часть)"),
    "view_back_road": ("后视图（车尾端）", "Rear View (tail end)", "Vista trasera (extremo trasero)", "Вид сзади (задняя часть)"),
    "view_top": ("顶视图", "Top View", "Vista superior", "Вид сверху"),
    "view_iso1": ("3D 等轴测视图 1 · 柜门外侧视角", "3D Isometric View 1 · door side", "Vista isométrica 3D 1 · lado de la puerta", "3D-изометрия 1 · со стороны дверей"),
    "view_iso2": ("3D 等轴测视图 2 · 反向视角（封闭端）", "3D Isometric View 2 · opposite angle (closed end)", "Vista isométrica 3D 2 · ángulo opuesto (extremo cerrado)", "3D-изометрия 2 · противоположный ракурс (закрытый торец)"),
    "view_iso1_road": ("3D 等轴测视图 1 · 车尾外侧视角", "3D Isometric View 1 · rear side", "Vista isométrica 3D 1 · lado trasero", "3D-изометрия 1 · со стороны задней части"),
    "view_iso2_road": ("3D 等轴测视图 2 · 反向视角（车头端）", "3D Isometric View 2 · opposite angle (head end)", "Vista isométrica 3D 2 · ángulo opuesto (extremo delantero)", "3D-изометрия 2 · противоположный ракурс (передняя часть)"),
    "label_door": ("柜门方向", "DOOR", "PUERTA", "ДВЕРИ"),
    "label_closed_end": ("封闭端", "CLOSED END", "EXTREMO CERRADO", "ЗАКРЫТЫЙ ТОРЕЦ"),
    "label_tail": ("车尾方向", "REAR", "PARTE TRASERA", "ЗАДНЯЯ ЧАСТЬ"),
    "label_head": ("车头方向", "FRONT", "PARTE DELANTERA", "ПЕРЕДНЯЯ ЧАСТЬ"),
    "axis_x": ("X 长度", "X Length", "X Largo", "X Длина"),
    "axis_y": ("Y 宽度", "Y Width", "Y Ancho", "Y Ширина"),
    "axis_z": ("Z 高度", "Z Height", "Z Alto", "Z Высота"),
    "legend_colors_title": ("颜色图例", "Colour Legend", "Leyenda de colores", "Цветовая легенда"),
    "door_clearance": ("门洞尺寸", "Door opening", "Abertura de puerta", "Проём двери"),

    # ---------- warnings / notes ----------
    "warnings_title": ("校验提示与待确认事项", "Validation Notes & Items Requiring Confirmation", "Notas de validación y puntos a confirmar", "Замечания и пункты для подтверждения"),
    "no_warnings": ("在已提供数据与约束下，几何尺寸、重量及装载规则检查通过。", "Geometry, weight and loading-rule checks pass with the provided data and constraints.", "Las comprobaciones geométricas, de peso y de reglas de carga se cumplen con los datos y restricciones indicados.", "Проверки геометрии, веса и правил загрузки пройдены при указанных данных и ограничениях."),
    "disclaimer_title": ("说明与免责声明", "Notes & Disclaimer", "Notas y descargo de responsabilidad", "Примечания и отказ от ответственности"),
    "disclaimer": ("本报告仅作为装箱规划与可视化辅助结果，不构成运输安全认证或承运承诺。设备参数为公开参考值，实际订舱与装柜前请向承运人或货代确认设备尺寸、载重、地板承载、重心、绑扎方案、道路/港口超限许可及船公司接载条件。", "This report is a loading-planning and visualisation aid only; it is not a transport-safety certification or carrier commitment. Equipment parameters are public reference values — confirm actual dimensions, payload, floor strength, centre of gravity, lashing, road/port out-of-gauge permits and carrier acceptance with the carrier or forwarder before booking and loading.", "Este informe es solo una ayuda de planificación y visualización; no constituye certificación de seguridad del transporte ni compromiso del transportista. Los parámetros del equipo son valores de referencia públicos: confirme dimensiones reales, carga útil, resistencia del piso, centro de gravedad, amarre, permisos de sobredimensionado y aceptación del transportista antes de reservar y cargar.", "Этот отчёт является только вспомогательным средством планирования и визуализации и не является сертификацией безопасности перевозки или обязательством перевозчика. Параметры оборудования — справочные значения; до бронирования и погрузки подтвердите у перевозчика или экспедитора фактические размеры, полезную нагрузку, прочность пола, центр тяжести, крепление, разрешения на негабарит и условия приёма груза."),
    "disclaimer_volume": ("体积利用率按货物外包装体积 ÷ 设备参考容积计算，不代表实际可继续装载的空间；剩余长度/宽度/高度为各方向最大余量，不构成连续空余长方体。", "Volume utilization = cargo package volume ÷ equipment reference capacity; it does not represent remaining usable space. Remaining length/width/height are per-axis maxima and do not form one contiguous free cuboid.", "Utilización del volumen = volumen de bultos ÷ capacidad de referencia del equipo; no representa el espacio disponible restante. La longitud/anchura/altura restantes son máximos por eje y no forman un paralelepípedo libre contiguo.", "Использование объёма = объём грузовых мест ÷ справочный объём оборудования; не отражает оставшееся полезное пространство. Остатки длины/ширины/высоты — максимумы по осям и не образуют единый свободный параллелепипед."),
    "disclaimer_weight": ("重心与重量分布基于箱单提供的毛重计算，未包含托盘、绑扎或衬垫重量。", "Centre of gravity and weight distribution are computed from the gross weights supplied in the packing list and exclude pallets, lashing or dunnage.", "El centro de gravedad y la distribución de peso se calculan con los pesos brutos del packing list y excluyen palés, amarres o material de estiba.", "Центр тяжести и распределение веса рассчитаны по весам брутто из упаковочного листа без учёта паллет, крепления и подкладок."),

    # ---------- unloaded / plan summary ----------
    "unloaded_title": ("未装载货物", "Unloaded Cargo", "Carga no cargada", "Неразмещённый груз"),
    "unloaded_note": ("以下货物因尺寸、门洞、单件重量或约束原因未能装入所选柜型组合，请调整柜型或货物数据后重试。", "The following items could not be loaded into the selected equipment combination due to size, door, unit weight or constraint reasons. Adjust equipment or cargo data and try again.", "Los siguientes bultos no pudieron cargarse en la combinación de equipos seleccionada por tamaño, puerta, peso unitario o restricciones. Ajuste el equipo o los datos e inténtelo de nuevo.", "Следующие места не размещены в выбранном оборудовании из-за размеров, дверей, веса места или ограничений. Измените оборудование или данные груза и повторите расчёт."),
    "col_pkg": ("箱号", "Package No.", "N.º de bulto", "№ места"),
    "col_desc": ("品名", "Description", "Descripción", "Описание"),
    "col_model": ("型号", "Model", "Modelo", "Модель"),
    "col_qty": ("数量", "Qty", "Cant.", "Кол-во"),
    "col_reason": ("原因", "Reason", "Motivo", "Причина"),
    "plan_summary_title": ("方案汇总", "Plan Summary", "Resumen del plan", "Сводка плана"),
    "col_container": ("集装箱", "Container", "Contenedor", "Контейнер"),
    "col_type": ("柜型", "Equipment", "Tipo de equipo", "Тип оборудования"),
    "col_status": ("状态", "Status", "Estado", "Статус"),
    "col_util": ("体积利用率", "Volume util.", "Util. volumen", "Исп. объёма"),
    "col_weight": ("货物毛重", "Cargo weight", "Peso carga", "Вес груза"),
    "col_notes": ("提示", "Notes", "Notas", "Примечания"),
    "total_containers": ("共 {n} 个集装箱", "{n} container(s) in total", "{n} contenedor(es) en total", "Всего контейнеров: {n}"),
    "summary_hint": ("各柜独立数据见后续页", "Per-container details follow on the next pages", "Los datos por contenedor figuran en las páginas siguientes", "Данные по каждому контейнеру — на следующих страницах"),
    "equipment_params": ("设备参数", "Equipment parameters", "Parámetros del equipo", "Параметры оборудования"),

    # ---------- data validation issues ----------
    "issue_dim_missing": ("「{pkg}」缺少尺寸数据（长 / 宽 / 高）", "“{pkg}” is missing dimensions (L / W / H)", "«{pkg}» no tiene dimensiones (L / A / Al)", "«{pkg}»: не указаны размеры (Д / Ш / В)"),
    "issue_dim_invalid": ("「{pkg}」尺寸无效（存在 ≤ 0 的数值）", "“{pkg}” has invalid dimensions (value ≤ 0)", "«{pkg}» tiene dimensiones no válidas (valor ≤ 0)", "«{pkg}»: недопустимые размеры (значение ≤ 0)"),
    "issue_qty_invalid": ("「{pkg}」件数无效（应为 ≥ 1 的整数）", "“{pkg}” has invalid quantity (must be an integer ≥ 1)", "«{pkg}» tiene cantidad no válida (entero ≥ 1)", "«{pkg}»: недопустимое количество (целое ≥ 1)"),
    "issue_weight_missing": ("「{pkg}」缺少毛重", "“{pkg}” is missing gross weight", "«{pkg}» no tiene peso bruto", "«{pkg}»: не указан вес брутто"),
    "issue_weight_invalid": ("「{pkg}」毛重无效（应 > 0）", "“{pkg}” has invalid gross weight (must be > 0)", "«{pkg}» tiene peso bruto no válido (debe ser > 0)", "«{pkg}»: недопустимый вес брутто (должен быть > 0)"),
    "issue_cbm_mismatch": ("「{pkg}」原始体积 {original} m³ 与按尺寸计算 {calc} m³ 相差 {pct}%（容差 {tol}%）", "“{pkg}” original volume {original} m³ differs from dimension-based {calc} m³ by {pct}% (tolerance {tol}%)", "El volumen original de «{pkg}» ({original} m³) difiere del calculado ({calc} m³) en {pct}% (tolerancia {tol}%)", "«{pkg}»: исходный объём {original} м³ отличается от расчётного {calc} м³ на {pct}% (допуск {tol}%)"),
    "issue_unit_inferred": ("第 {line} 行尺寸单位未标注，已推断为 {unit}，请确认", "Row {line}: dimension unit not stated, inferred as {unit} — please confirm", "Fila {line}: unidad de dimensión no indicada, inferida como {unit}; confirme", "Строка {line}: единица размеров не указана, принята как {unit} — проверьте"),
    "issue_weight_basis_note": ("第 {line} 行按「整行合计」重量换算为单件毛重，请确认", "Row {line}: line-total weight was converted to per-package gross weight — please confirm", "Fila {line}: el peso total de la línea se convirtió a peso bruto por bulto; confirme", "Строка {line}: вес по строке пересчитан на одно место — проверьте"),
    "issue_desc_missing": ("「{pkg}」品名为空", "“{pkg}” has no description", "«{pkg}» no tiene descripción", "«{pkg}»: не указано описание"),
    "issue_pkg_no_generated": ("第 {line} 行缺少箱号，已生成临时编号 {pkg}", "Row {line}: missing package number, generated temporary ID {pkg}", "Fila {line}: falta n.º de bulto, se generó el ID temporal {pkg}", "Строка {line}: нет номера места, создан временный № {pkg}"),
    "issue_dup_pkg": ("箱号「{pkg}」重复，请确认", "Duplicate package number “{pkg}” — please check", "N.º de bulto duplicado «{pkg}»; verifique", "Повторяющийся № места «{pkg}» — проверьте"),
    "issue_total_row_skipped": ("已跳过合计行：{text}", "Skipped total row: {text}", "Se omitió la fila de total: {text}", "Пропущена итоговая строка: {text}"),
    "issue_weight_suspicious": ("「{pkg}」单件毛重 {weight} kg 相对体积明显异常，请确认", "“{pkg}” unit gross weight {weight} kg looks abnormal for its volume — please check", "El peso bruto unitario de «{pkg}» ({weight} kg) parece anómalo para su volumen; verifique", "«{pkg}»: вес брутто {weight} кг явно не соответствует объёму — проверьте"),
    "issue_dims_large": ("「{pkg}」单件尺寸 {dims} mm 可能超出常见柜型，请确认", "“{pkg}” unit dimensions {dims} mm may exceed common equipment — please check", "Las dimensiones unitarias de «{pkg}» ({dims} mm) pueden superar equipos habituales; verifique", "«{pkg}»: размеры места {dims} мм могут превышать габариты обычного оборудования — проверьте"),
    "issue_no_rows": ("未识别到有效货物行", "No valid cargo rows were recognised", "No se reconocieron filas de carga válidas", "Не распознано ни одной строки груза"),
    "issue_unit_conflict": ("「{pkg}」朝向要求（{up_face} 朝上）与禁止翻转/倾斜或底面朝下设置冲突，无可用姿态", "“{pkg}” orientation requirement ({up_face} up) conflicts with no-flip/no-tilt or bottom-down settings; no valid posture", "El requisito de orientación de «{pkg}» ({up_face} arriba) entra en conflicto con las opciones de no voltear/no inclinar o base abajo; sin postura válida", "«{pkg}»: требование ориентации ({up_face} вверх) противоречит запрету кантования/наклона или основанию вниз; допустимых положений нет"),
    "issue_no_weight_all": ("未提供有效毛重数据，重量与重心无法校验", "No valid gross weight data provided; weight and centre of gravity cannot be checked", "No se indicaron pesos brutos válidos; no se pueden comprobar peso ni centro de gravedad", "Не указаны корректные веса брутто; вес и центр тяжести проверить невозможно"),

    # ---------- layout validation issues ----------
    "issue_out_of_bounds": ("「{pkg}」超出集装箱内部边界", "“{pkg}” is outside the container internal bounds", "«{pkg}» está fuera de los límites interiores del contenedor", "«{pkg}» выходит за внутренние габариты контейнера"),
    "issue_gap_wall": ("「{pkg}」与柜壁间距不足安全间隙", "“{pkg}” is closer to a container wall than its required safety gap", "«{pkg}» está más cerca de una pared que su holgura de seguridad", "«{pkg}» расположен ближе к стенке, чем требует безопасный зазор"),
    "issue_collision": ("「{a}」与「{b}」发生碰撞或未满足间距/禁止接触要求", "“{a}” and “{b}” collide or violate clearance / no-contact requirements", "«{a}» y «{b}» colisionan o incumplen la holgura / prohibición de contacto", "«{a}» и «{b}» пересекаются или нарушают зазор / запрет контакта"),
    "issue_support_missing": ("「{pkg}」底部悬空，缺少支撑", "“{pkg}” is suspended with no support underneath", "«{pkg}» está suspendido sin apoyo debajo", "«{pkg}» висит без опоры снизу"),
    "issue_support_insufficient": ("「{pkg}」底部支撑面积不足（仅 {pct}%，要求 ≥ 60%）", "“{pkg}” has insufficient bottom support ({pct}% only; ≥ 60% required)", "«{pkg}» tiene apoyo inferior insuficiente (solo {pct}%; se requiere ≥ 60%)", "«{pkg}»: недостаточная площадь опоры ({pct}%; требуется ≥ 60%)"),
    "issue_stack_not_allowed": ("「{pkg}」放置在「{below}」上，但下方货物不允许被压叠", "“{pkg}” is placed on “{below}”, which does not allow cargo on top", "«{pkg}» se colocó sobre «{below}», que no permite carga encima", "«{pkg}» размещён на «{below}», который не допускает груз сверху"),
    "issue_stack_same_type_only": ("「{pkg}」放置在「{below}」上，违反“仅同类叠放”限制（只能与同类货物上下叠放）", "“{pkg}” is placed on “{below}”, violating the “same-type stacking only” rule (only identical cargo types may stack together)", "«{pkg}» se colocó sobre «{below}», incumpliendo la regla de «solo apilar carga igual» (solo pueden apilarse cargas del mismo tipo)", "«{pkg}» размещён на «{below}» с нарушением правила «только однотипное штабелирование» (штабелировать можно только однотипный груз)"),
    "issue_stack_layers": ("「{pkg}」所在堆垛达到 {layers} 层，超过允许最大叠放层数 {max}", "The stack containing “{pkg}” reaches {layers} layers, exceeding its maximum of {max}", "La pila que contiene «{pkg}» alcanza {layers} capas, superando el máximo de {max}", "Штабель с «{pkg}» достигает {layers} ярусов при пределе {max}"),
    "issue_top_load": ("「{pkg}」顶部承受载荷 {load} kg，超过最大顶部承重 {max} kg", "“{pkg}” carries {load} kg on top, exceeding its {max} kg top-load limit", "«{pkg}» soporta {load} kg encima, superando su límite de {max} kg", "«{pkg}»: нагрузка сверху {load} кг превышает предел {max} кг"),
    "issue_top_load_unknown": ("「{pkg}」允许被压叠但未提供顶部承重数据，需人工确认", "“{pkg}” allows cargo on top but has no top-load rating — manual confirmation required", "«{pkg}» permite carga encima pero no tiene límite de carga superior; requiere confirmación manual", "«{pkg}» допускает груз сверху, но грузоподъёмность сверху не указана — требуется подтверждение"),
    "issue_orientation": ("「{pkg}」当前姿态/旋转不符合该货物的旋转、翻转或朝向约束", "“{pkg}” current posture/rotation violates its rotation, flipping or orientation constraints", "La postura/rotación actual de «{pkg}» incumple sus restricciones de giro, volteo u orientación", "Текущее положение/поворот «{pkg}» нарушает ограничения по повороту, кантованию или ориентации"),
    "issue_must_floor": ("「{pkg}」必须底面贴地，但被放置在 z = {z} mm", "“{pkg}” must sit on the floor but is placed at z = {z} mm", "«{pkg}» debe apoyarse en el piso pero está a z = {z} mm", "«{pkg}» должен стоять на полу, но размещён на z = {z} мм"),
    "issue_door_blocked": ("「{pkg}」在允许姿态下无法通过门洞（{door_w} × {door_h} mm）", "“{pkg}” cannot pass the door opening ({door_w} × {door_h} mm) in any allowed posture", "«{pkg}» no puede pasar la puerta ({door_w} × {door_h} mm) en ninguna postura permitida", "«{pkg}» не проходит в дверной проём ({door_w} × {door_h} мм) ни в одном допустимом положении"),
    "issue_door_rotated": ("「{pkg}」最终姿态无法直接通过门洞，需在柜内转向，请确认可操作性", "“{pkg}” final posture cannot pass the door directly; in-container rotation is required — confirm feasibility", "La postura final de «{pkg}» no pasa directamente por la puerta; requiere giro dentro del contenedor; confirme su viabilidad", "Итоговое положение «{pkg}» не проходит прямо в двери; требуется разворот внутри контейнера — подтвердите выполнимость"),
    "issue_overweight": ("货物总毛重 {weight} kg 超过可用载重上限 {limit} kg", "Total cargo gross weight {weight} kg exceeds the usable payload limit of {limit} kg", "El peso bruto total de la carga ({weight} kg) supera el límite de carga útil ({limit} kg)", "Общий вес брутто {weight} кг превышает доступный предел полезной нагрузки {limit} кг"),
    "issue_payload_unknown": ("柜型缺少载重或自重参数，无法确认是否超载", "Equipment payload/tare parameters are missing; overload cannot be confirmed", "Faltan parámetros de carga útil/tara del equipo; no se puede confirmar la sobrecarga", "Не указаны полезная нагрузка/тара оборудования; перегруз проверить невозможно"),
    "issue_cg_long": ("纵向重心偏{side}（偏离柜体中心 {pct}%），请确认重量分布", "Longitudinal centre of gravity is biased toward the {side} ({pct}% off container centre) — confirm weight distribution", "El centro de gravedad longitudinal está desplazado hacia {side} ({pct}% respecto al centro); confirme la distribución de peso", "Продольный центр тяжести смещён {side} (на {pct}% от центра контейнера) — проверьте распределение веса"),
    "issue_cg_width": ("横向重心偏{side}（偏离柜体中线 {pct}%），请确认重量分布", "Transverse centre of gravity is biased to the {side} ({pct}% off the centreline) — confirm weight distribution", "El centro de gravedad transversal está desplazado hacia {side} ({pct}% respecto a la línea central); confirme la distribución", "Поперечный центр тяжести смещён {side} (на {pct}% от оси контейнера) — проверьте распределение веса"),
    "dir_front": ("前部（封闭端）", "front (closed end)", "delantera (extremo cerrado)", "вперёд (к закрытому торцу)"),
    "dir_rear": ("后部（柜门端）", "rear (door end)", "trasera (lado puerta)", "назад (к дверям)"),
    "dir_left": ("左侧", "left", "izquierda", "влево"),
    "dir_right": ("右侧", "right", "derecha", "вправо"),
    "issue_special_fr": ("40FR 为开放式平台框架柜：本方案仅按平台边界建模，未校验绑扎、超限及角柱结构，请向承运人/货代确认", "40FR is an open flat-rack platform: this plan models platform bounds only and does not verify lashing, out-of-gauge limits or corner-post structure — confirm with the carrier/forwarder", "El 40FR es una plataforma flat rack abierta: este plan solo modela los límites de la plataforma y no verifica amarres, excesos de dimensiones ni postes de esquina; confirme con el transportista/transitario", "40FR — открытая платформа-флэтрек: план учитывает только границы платформы и не проверяет крепление, негабарит и угловые стойки — подтвердите у перевозчика/экспедитора"),
    "issue_special_ot": ("40OT 为顶部开口柜：本方案未模拟吊装作业及超高/超宽超限，请确认顶部开口装载与绑扎方案", "40OT is an open-top container: this plan does not simulate crane handling or over-height/over-width limits — confirm top-loading and lashing arrangements", "El 40OT es un contenedor open top: este plan no simula la manipulación con grúa ni límites de sobrealtura/sobreanchura; confirme la carga superior y el amarre", "40OT — контейнер с открытым верхом: план не моделирует крановые операции и ограничения по высоте/ширине — подтвердите схему верхней загрузки и крепления"),
    "issue_special_45hq": ("45HQ 设备与航线可用性因船公司而异，订舱前请确认", "45HQ equipment availability varies by carrier and trade lane — confirm before booking", "La disponibilidad de equipos 45HQ varía según el transportista y la ruta; confirme antes de reservar", "Доступность 45HQ зависит от перевозчика и направления — уточните перед бронированием"),
    "issue_special_road": ("公路平板车为开放式平板结构：本方案仅按有效装载平台尺寸与模型高度上限建模，未校验道路限高/限重、超限许可、绑扎固定及轴荷分配，请与承运人确认", "Road flatbed trailer is an open platform: this plan models the usable platform envelope only and does not verify road height/weight limits, out-of-gauge permits, lashing or axle-load distribution — confirm with the carrier", "La plataforma de carretera es una estructura abierta: este plan solo modela el gálibo útil de la plataforma y no verifica límites de altura/peso por carretera, permisos de sobredimensionado, amarres ni reparto de carga por eje; confirme con el transportista", "Автомобильная платформа — открытая конструкция: план учитывает только полезные габариты платформы и не проверяет дорожные ограничения по высоте/массе, разрешения на негабарит, крепление и распределение нагрузки по осям — подтвердите у перевозчика"),

    # ---------- packing / unloaded ----------
    "issue_unloaded_size": ("「{pkg}」尺寸超出所选柜型的内部尺寸或可用姿态", "“{pkg}” exceeds the internal dimensions or allowed postures of the selected equipment", "«{pkg}» supera las dimensiones interiores o posturas permitidas del equipo seleccionado", "«{pkg}» превышает внутренние размеры или допустимые положения выбранного оборудования"),
    "issue_unloaded_door": ("「{pkg}」在允许姿态下无法通过所选柜型的门洞", "“{pkg}” cannot pass the door opening of the selected equipment in any allowed posture", "«{pkg}» no puede pasar la puerta del equipo seleccionado en ninguna postura permitida", "«{pkg}» не проходит в дверной проём выбранного оборудования ни в одном допустимом положении"),
    "issue_unloaded_weight": ("「{pkg}」单件毛重超过所选柜型可用载重", "“{pkg}” unit gross weight exceeds the usable payload of the selected equipment", "El peso bruto unitario de «{pkg}» supera la carga útil del equipo seleccionado", "Вес брутто «{pkg}» превышает доступную полезную нагрузку выбранного оборудования"),
    "issue_unloaded_orientation": ("「{pkg}」的朝向/翻转/旋转约束互相冲突，无可用姿态", "“{pkg}” has conflicting orientation/flip/rotation constraints and no valid posture", "«{pkg}» tiene restricciones de orientación/volteo/giro en conflicto y ninguna postura válida", "У «{pkg}» противоречивые ограничения ориентации/кантования/поворота; допустимых положений нет"),
    "issue_unloaded_space": ("「{pkg}」柜内剩余空间无法容纳", "“{pkg}” does not fit in the remaining container space", "«{pkg}» no cabe en el espacio restante del contenedor", "«{pkg}» не помещается в оставшееся пространство контейнера"),
    "issue_unloaded_time": ("「{pkg}」计算超时未安排，请减少货物数量或重试", "“{pkg}” was not placed because the calculation timed out — reduce cargo quantity or retry", "«{pkg}» no se colocó por tiempo de cálculo agotado; reduzca la cantidad o reintente", "«{pkg}» не размещён из-за превышения времени расчёта — уменьшите количество или повторите"),
    "issue_cost_missing": ("未完整录入各柜型运价，最低成本目标已回退为按柜数比较", "Freight rates are incomplete; the lowest-cost objective fell back to container count", "Las tarifas no están completas; el objetivo de menor coste se sustituyó por número de contenedores", "Тарифы указаны не полностью; цель минимальной стоимости заменена сравнением по числу контейнеров"),
    "issue_truncated_plan": ("方案计算达到时间上限，部分货物未安排，请减少货物数量或简化柜型组合后重试", "The plan reached its time limit and some cargo was not placed — reduce cargo quantity or simplify the equipment selection and retry", "El plan alcanzó el límite de tiempo y parte de la carga no se colocó; reduzca la cantidad o simplifique la selección de equipos", "Расчёт достиг лимита времени, часть груза не размещена — уменьшите количество или упростите выбор оборудования"),
    "issue_door_top_open": ("开放式柜型不校验门洞，仅按模型包络校验", "Open equipment does not check door clearance; only the modelled envelope is checked", "Los equipos abiertos no comprueban la puerta; solo se valida la envolvente modelada", "Для открытого оборудования проём дверей не проверяется; проверяется только modelled envelope"),
    "issue_no_instances": ("没有可装箱的货物", "No cargo to load", "No hay carga para cargar", "Нет груза для загрузки"),
    "issue_no_equipment": ("请至少选择一种柜型", "Select at least one equipment type", "Seleccione al menos un tipo de equipo", "Выберите хотя бы один тип оборудования"),
    "issue_not_confirmed": ("请先确认识别后的货物数据", "Confirm the recognised cargo data first", "Confirme primero los datos de la carga", "Сначала подтвердите распознанные данные груза"),

    "table_note_weight": ("毛重列为所示件数的合计毛重", "Weight column = total gross weight for the displayed count", "La columna Peso es el peso bruto total de la cantidad mostrada", "Столбец «Вес» — общий вес брутто для указанного количества"),
    "weight_dist_short": ("前后 / 左右重量", "Front/Rear · Left/Right weight", "Peso delante/detrás · izq./der.", "Вес спереди/сзади · слева/справа"),
    "legend_rot_icon": ("允许水平旋转（角度按货物属性）", "Horizontal rotation allowed (angles per cargo setting)", "Rotación horizontal permitida (según ajuste de la carga)", "Разрешён поворот по горизонтали (по настройке груза)"),
    "legend_stack_icon": ("可被压叠，标注数字为最大叠放层数", "Stackable; shown number = max layers", "Apilable; el número indica las capas máximas", "Допускает груз сверху; число — макс. ярусов"),
    "legend_topload_icon": ("顶部最大承重（标注 kg 为上限）", "Max top load (kg value shown)", "Carga superior máx. (valor en kg)", "Макс. нагрузка сверху (значение в кг)"),
    "legend_gap_icon": ("需预留安全间隙（标注 mm 为间隙值）", "Safety gap required (mm value shown)", "Holgura de seguridad requerida (valor en mm)", "Требуется безопасный зазор (значение в мм)"),
    "legend_colors_heading": ("货物颜色", "Cargo colours", "Colores de la carga", "Цвета груза"),
    "status_legend_title": ("结果状态说明", "Result status legend", "Leyenda de estados del resultado", "Пояснение статусов результата"),
    "plan_total_cost": ("总运输成本（按录入运价）", "Total freight cost (entered rates)", "Coste total del transporte (tarifas introducidas)", "Общая стоимость перевозки (по введённым тарифам)"),
    "not_available": ("无 / 未完整录入", "N/A / incomplete", "N/D / incompleto", "Н/Д / не полностью"),
    "col_internal_dims": ("内部尺寸 (mm)", "Internal dims (mm)", "Dim. interiores (mm)", "Внутр. размеры (мм)"),
    "equipment_note": ("设备参数为参考值，订舱前请核实", "Equipment values are for reference; verify before booking", "Valores de equipo de referencia; verifique antes de reservar", "Параметры оборудования справочные; проверьте перед бронированием"),
    "legend_floor_icon": ("必须底面贴地", "Must sit on the floor", "Debe apoyarse en el piso", "Только на полу"),
    "legend_fragile_icon": ("易碎品", "Fragile", "Frágil", "Хрупкий груз"),
    "legend_bottom_icon": ("底面朝下（原始顶面朝上）", "Bottom face down (original top face up)", "Base hacia abajo (cara superior original arriba)", "Основание вниз (исходный верх сверху)"),
    "legend_flip_icon": ("允许翻转（可侧放/倒置）", "Flipping allowed (side or upside down)", "Volteo permitido (de lado o invertido)", "Кантование разрешено (на бок или вверх дном)"),
    "legend_noflip_icon": ("禁止翻转（仅可水平旋转）", "No flipping (horizontal rotation only)", "Sin volteo (solo rotación horizontal)", "Кантование запрещено (только поворот по горизонтали)"),
    "legend_tilt_icon": ("允许倾斜", "Tilting allowed", "Inclinación permitida", "Наклон разрешён"),
    "legend_notilt_icon": ("禁止倾斜", "No tilting", "Inclinación prohibida", "Наклон запрещён"),
    "legend_norot_icon": ("禁止水平旋转", "No horizontal rotation", "Sin rotación horizontal", "Поворот запрещён"),
    "legend_nostack_icon": ("不可叠放（不得压货）", "Not stackable (no cargo on top)", "No apilable (nada encima)", "Штабелирование запрещено"),
    "legend_same_type_icon": ("仅同类叠放", "Same-type stacking only", "Solo apilado entre carga igual", "Только однотипное штабелирование"),
    "legend_topload_unknown_icon": ("顶部承重资料不足，需确认", "Top-load capacity not provided — confirm", "Capacidad de carga superior no indicada: confirmar", "Грузоподъёмность сверху не указана — подтвердить"),
    "legend_nocontact_icon": ("禁止与其他货物接触", "No contact with other cargo", "Sin contacto con otra carga", "Контакт с другими грузами запрещён"),

    "insight_volume": ("货物总体积约 {volume} m³；仅从体积看，首个候选柜型（参考容积 {ref} m³）利用率约 {util}%。体积估算不能替代几何装箱校验。", "Total cargo volume ≈ {volume} m³; volume-only estimate for the first candidate equipment (reference capacity {ref} m³) is about {util}% utilization. Volume alone cannot replace geometric packing checks.", "Volumen total de la carga ≈ {volume} m³; la estimación solo por volumen para el primer equipo candidato (capacidad {ref} m³) es de ~{util}% de utilización. El volumen por sí solo no sustituye la comprobación geométrica.", "Общий объём груза ≈ {volume} м³; оценка только по объёму для первого кандидата (справочный объём {ref} м³) — около {util}%. Объём не заменяет геометрическую проверку укладки."),
    "insight_overweight": ("货物总毛重 {weight} kg 超过 {ctype} 的可用载重上限 {limit} kg，请改用更大载重柜型或拆柜。", "Total cargo gross weight {weight} kg exceeds the usable payload limit of {ctype} ({limit} kg); choose higher-payload equipment or split the load.", "El peso bruto total ({weight} kg) supera la carga útil de {ctype} ({limit} kg); elija un equipo con mayor capacidad o divida la carga.", "Общий вес брутто {weight} кг превышает предел полезной нагрузки {ctype} ({limit} кг); выберите оборудование с большей грузоподъёмностью или разделите груз."),
    "insight_stack_tip": ("当前所有货物默认「不可叠放」。若部分包装允许承压，请在「货物属性」中设置允许上方压货、最大叠放层数与顶部承重，可显著提高空间利用率。", "All cargo currently uses the default “not stackable” setting. If some packages may support loads, configure allow-on-top, max layers and top-load limits in Cargo Attributes to improve utilisation.", "Toda la carga usa la opción predeterminada «no apilable». Si algunos bultos admiten carga encima, configure en Atributos de carga la opción de apilado, las capas máximas y la carga superior para mejorar la utilización.", "Для всего груза по умолчанию задано «не штабелировать». Если часть мест допускает нагрузку сверху, укажите в «Свойствах груза» штабелирование, максимум ярусов и нагрузку сверху — это заметно повысит использование объёма."),
    "insight_cbm_note": ("部分货物未提供原始 CBM，系统已按尺寸计算总体积；可在数据表中核对。", "Some items had no original CBM; total volume was calculated from dimensions and can be reviewed in the data table.", "Algunos bultos no tenían CBM original; el volumen total se calculó por dimensiones y puede revisarse en la tabla de datos.", "Для части грузов не указан исходный объём; он рассчитан по размерам и доступен для проверки в таблице данных."),
    "insight_heavy_tip": ("存在重量/体积差异较大的货物，建议比较「更低运输成本」与「更均衡重量分布」方案，并确认重心提示。", "Cargo with very different weight/volume ratios is present; compare the lowest-cost and balanced-weight plans and review centre-of-gravity notes.", "Hay carga con relaciones peso/volumen muy distintas; compare los planes de menor coste y de peso equilibrado y revise las notas del centro de gravedad.", "Есть грузы с сильно различающейся плотностью; сравните планы минимальной стоимости и сбалансированного распределения веса и проверьте замечания о центре тяжести."),
    "insight_data_errors": ("货物数据存在 {n} 项错误，请先在「上传与识别」步骤修正后再进行装箱计算。", "Cargo data has {n} error(s); fix them in the Upload & Recognise step before packing.", "Los datos de la carga tienen {n} error(es); corríjalos en el paso de Carga y datos antes de calcular.", "В данных груза {n} ошибк(и); исправьте их на шаге распознавания перед расчётом."),

    # ---------- parser notes ----------
    "ocr_used": ("扫描版 PDF：已使用 Windows OCR 识别 {pages} 页图像，识别结果请逐项核对", "Scanned PDF: Windows OCR was used on {pages} page image(s) — please verify every recognised field", "PDF escaneado: se usó OCR de Windows en {pages} página(s); verifique cada campo reconocido", "Сканированный PDF: выполнен OCR Windows для {pages} стр. — проверьте каждое распознанное поле"),
    "ocr_failed": ("扫描版 PDF 的 OCR 识别失败：{error}", "OCR failed for the scanned PDF: {error}", "Error de OCR en el PDF escaneado: {error}", "Ошибка OCR для сканированного PDF: {error}"),
    "ocr_no_result": ("PDF 无可提取文本，且未能从页面图像中识别出表格；请改用 Excel/CSV 或手动录入", "The PDF has no extractable text and no table could be recognised from page images; use Excel/CSV or enter data manually", "El PDF no tiene texto extraíble y no se reconoció ninguna tabla en las imágenes; use Excel/CSV o introduzca los datos manualmente", "В PDF нет извлекаемого текста и не распознана таблица на изображениях; используйте Excel/CSV или введите данные вручную"),
    "pdf_heuristic": ("PDF 文本布局非标准，已按行启发式解析，请仔细核对识别结果", "The PDF text layout is non-standard and was parsed heuristically by line — please verify the result carefully", "El diseño de texto del PDF no es estándar y se analizó por líneas de forma heurística; verifique el resultado", "Нестандартная текстовая вёрстка PDF разобрана эвристически по строкам — внимательно проверьте результат"),
    "cbm_auto_calculated": ("共 {n} 行未提供原始 CBM，已按 长×宽×高 自动计算体积并换算为立方米（m³），请核对", "{n} row(s) had no original CBM; volume was calculated from L×W×H in cubic metres (m³) — please verify", "{n} fila(s) sin CBM original; el volumen se calculó como L×A×H en metros cúbicos (m³); verifique", "Для {n} строк исходный объём не указан; он рассчитан как Д×Ш×В в кубических метрах (м³) — проверьте"),
    "header_not_found": ("未检测到标准表头，已按数值顺序启发式推断列，请核对识别结果", "No standard header was detected; columns were inferred heuristically from numeric order — please verify", "No se detectó una cabecera estándar; las columnas se infirieron por orden numérico; verifique", "Стандартная шапка не найдена; столбцы определены эвристически по порядку чисел — проверьте"),
    "parse_failed": ("文件解析失败：{error}", "File parsing failed: {error}", "Error al analizar el archivo: {error}", "Ошибка разбора файла: {error}"),
    "unsupported_file": ("不支持的文件类型：{ext}（支持 .xlsx / .xls / .csv / .pdf）", "Unsupported file type: {ext} (supported: .xlsx / .xls / .csv / .pdf)", "Tipo de archivo no admitido: {ext} (admitidos: .xlsx / .xls / .csv / .pdf)", "Неподдерживаемый тип файла: {ext} (поддерживаются .xlsx / .xls / .csv / .pdf)"),
    "face_top": ("顶面", "Top", "Cara superior", "Верхняя грань"),
    "face_bottom": ("底面", "Bottom", "Base", "Основание"),
    "face_front": ("前面", "Front", "Frente", "Передняя грань"),
    "face_back": ("后面", "Back", "Parte trasera", "Задняя грань"),
    "face_left": ("左侧面", "Left", "Lado izquierdo", "Левая грань"),
    "face_right": ("右侧面", "Right", "Lado derecho", "Правая грань"),
    "face_any": ("不限制", "Any", "Cualquiera", "Любая"),
}

for _key, _vals in list(T.items()):
    if len(_vals) != 4:
        raise ValueError("translation tuple length error: " + _key)


def tr(lang, key, **params):
    """Translate key to lang (fallback zh, then key). Formats params when given."""
    idx = LANG_INDEX.get(lang, 0)
    entry = T.get(key)
    if entry is None:
        return key
    s = entry[idx] if idx < len(entry) and entry[idx] else entry[0]
    if params:
        try:
            # allow formatted numbers with comma decimals per locale
            return s.format(**params)
        except Exception:
            return s
    return s


def fmt_num(lang, value, decimals=2, thousands=False):
    """Format number for report. Uses dot decimals and thin-space-free grouping for all languages
    to keep column alignment and font shaping predictable."""
    try:
        value = float(value)
    except Exception:
        return str(value)
    if thousands:
        s = f"{value:,.{decimals}f}"
    else:
        s = f"{value:.{decimals}f}"
    return s


def format_issue(issue, lang="zh"):
    code = issue.get("code", "")
    key = code if code in T else "issue_" + code
    if key not in T:
        return issue.get("message") or code
    params = dict(issue.get("params") or {})
    # localise direction tokens such as side="front" used by CG warnings
    if "side" in params:
        dkey = "dir_" + str(params["side"])
        if dkey in T:
            params["side"] = tr(lang, dkey)
    return tr(lang, key, **params)
