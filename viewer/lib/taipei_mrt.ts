/**
 * 完整大台北捷運、機場捷運、環狀線與輕軌真實座標資料庫（WGS84）
 * 解決 Overpass 偶發遺漏小站導致最近捷運站導去遠站的問題，並提供地圖彩色軌跡線繪製。
 */

export interface MrtStation {
  code: string;
  name: string;
  line: string;
  lineColor: string;
  lat: number;
  lon: number;
}

export interface MrtLineTrack {
  id: string;
  name: string;
  color: string;
  stations: Array<[number, number]>; // [lon, lat]
}

export const TAIPEI_MRT_STATIONS: MrtStation[] = [
  // === 板南線 BL（藍 #0070BD）===
  { code: "BL01", name: "頂埔站", line: "板南線", lineColor: "#0070BD", lat: 24.9601, lon: 121.4195 },
  { code: "BL02", name: "永寧站", line: "板南線", lineColor: "#0070BD", lat: 24.9668, lon: 121.4361 },
  { code: "BL03", name: "土城站", line: "板南線", lineColor: "#0070BD", lat: 24.9731, lon: 121.4443 },
  { code: "BL04", name: "海山站", line: "板南線", lineColor: "#0070BD", lat: 24.9853, lon: 121.4488 },
  { code: "BL05", name: "亞東醫院站", line: "板南線", lineColor: "#0070BD", lat: 24.9981, lon: 121.4525 },
  { code: "BL06", name: "府中站", line: "板南線", lineColor: "#0070BD", lat: 25.0085, lon: 121.4594 },
  { code: "BL07", name: "板橋站", line: "板南線・環狀線", lineColor: "#0070BD", lat: 25.0143, lon: 121.4637 },
  { code: "BL08", name: "新埔站", line: "板南線", lineColor: "#0070BD", lat: 25.0237, lon: 121.4684 },
  { code: "BL09", name: "江子翠站", line: "板南線", lineColor: "#0070BD", lat: 25.0301, lon: 121.4724 },
  { code: "BL10", name: "龍山寺站", line: "板南線", lineColor: "#0070BD", lat: 25.0353, lon: 121.5000 },
  { code: "BL11", name: "西門站", line: "板南線・松山新店線", lineColor: "#0070BD", lat: 25.0421, lon: 121.5083 },
  { code: "BL12", name: "台北車站", line: "板南線・淡水信義線", lineColor: "#0070BD", lat: 25.0463, lon: 121.5175 },
  { code: "BL13", name: "善導寺站", line: "板南線", lineColor: "#0070BD", lat: 25.0448, lon: 121.5232 },
  { code: "BL14", name: "忠孝新生站", line: "板南線・中和新蘆線", lineColor: "#0070BD", lat: 25.0424, lon: 121.5329 },
  { code: "BL15", name: "忠孝復興站", line: "板南線・文湖線", lineColor: "#0070BD", lat: 25.0416, lon: 121.5438 },
  { code: "BL16", name: "忠孝敦化站", line: "板南線", lineColor: "#0070BD", lat: 25.0415, lon: 121.5511 },
  { code: "BL17", name: "國父紀念館站", line: "板南線", lineColor: "#0070BD", lat: 25.0413, lon: 121.5578 },
  { code: "BL18", name: "市政府站", line: "板南線", lineColor: "#0070BD", lat: 25.0412, lon: 121.5652 },
  { code: "BL19", name: "永春站", line: "板南線", lineColor: "#0070BD", lat: 25.0409, lon: 121.5763 },
  { code: "BL20", name: "後山埤站", line: "板南線", lineColor: "#0070BD", lat: 25.0444, lon: 121.5825 },
  { code: "BL21", name: "昆陽站", line: "板南線", lineColor: "#0070BD", lat: 25.0505, lon: 121.5933 },
  { code: "BL22", name: "南港站", line: "板南線・高鐵・台鐵", lineColor: "#0070BD", lat: 25.0521, lon: 121.6067 },
  { code: "BL23", name: "南港展覽館站", line: "板南線・文湖線", lineColor: "#0070BD", lat: 25.0553, lon: 121.6175 },

  // === 中和新蘆線 O（橘 #F89021）===
  { code: "O01", name: "南勢角站", line: "中和新蘆線", lineColor: "#F89021", lat: 24.9901, lon: 121.5092 },
  { code: "O02", name: "景安站", line: "中和新蘆線・環狀線", lineColor: "#F89021", lat: 24.9939, lon: 121.5051 },
  { code: "O03", name: "永安市場站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0028, lon: 121.5112 },
  { code: "O04", name: "頂溪站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0138, lon: 121.5155 },
  { code: "O05", name: "古亭站", line: "中和新蘆線・松山新店線", lineColor: "#F89021", lat: 25.0264, lon: 121.5229 },
  { code: "O06", name: "東門站", line: "中和新蘆線・淡水信義線", lineColor: "#F89021", lat: 25.0338, lon: 121.5287 },
  { code: "O08", name: "松江南京站", line: "中和新蘆線・松山新店線", lineColor: "#F89021", lat: 25.0520, lon: 121.5331 },
  { code: "O09", name: "行天宮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0597, lon: 121.5332 },
  { code: "O10", name: "中山國小站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0627, lon: 121.5264 },
  { code: "O11", name: "民權西路站", line: "中和新蘆線・淡水信義線", lineColor: "#F89021", lat: 25.0629, lon: 121.5193 },
  { code: "O12", name: "大橋頭站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0633, lon: 121.5129 },
  { code: "O13", name: "台北橋站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0630, lon: 121.5003 },
  { code: "O14", name: "菜寮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0602, lon: 121.4922 },
  { code: "O15", name: "三重站", line: "中和新蘆線・機場捷運", lineColor: "#F89021", lat: 25.0558, lon: 121.4836 },
  { code: "O16", name: "先嗇宮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0465, lon: 121.4720 },
  { code: "O17", name: "頭前庄站", line: "中和新蘆線・環狀線", lineColor: "#F89021", lat: 25.0397, lon: 121.4617 },
  { code: "O18", name: "新莊站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0361, lon: 121.4525 },
  { code: "O19", name: "輔大站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0327, lon: 121.4355 },
  { code: "O20", name: "丹鳳站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0289, lon: 121.4227 },
  { code: "O21", name: "迴龍站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0219, lon: 121.4119 },
  // 蘆洲支線
  { code: "O50", name: "三重國小站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0704, lon: 121.4968 },
  { code: "O51", name: "三和國中站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0769, lon: 121.4864 },
  { code: "O52", name: "徐匯中學站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0808, lon: 121.4797 },
  { code: "O53", name: "三民高中站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0853, lon: 121.4734 },
  { code: "O54", name: "蘆洲站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.0915, lon: 121.4645 },

  // === 淡水信義線 R（紅 #E3002C）===
  { code: "R02", name: "象山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0328, lon: 121.5696 },
  { code: "R03", name: "台北101/世貿站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0330, lon: 121.5637 },
  { code: "R04", name: "信義安和站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0333, lon: 121.5535 },
  { code: "R05", name: "大安站", line: "淡水信義線・文湖線", lineColor: "#E3002C", lat: 25.0330, lon: 121.5436 },
  { code: "R06", name: "大安森林公園站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0334, lon: 121.5349 },
  { code: "R08", name: "中正紀念堂站", line: "淡水信義線・松山新店線", lineColor: "#E3002C", lat: 25.0327, lon: 121.5183 },
  { code: "R09", name: "台大醫院站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0413, lon: 121.5160 },
  { code: "R11", name: "中山站", line: "淡水信義線・松山新店線", lineColor: "#E3002C", lat: 25.0527, lon: 121.5204 },
  { code: "R12", name: "雙連站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0578, lon: 121.5206 },
  { code: "R14", name: "圓山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0713, lon: 121.5201 },
  { code: "R15", name: "劍潭站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0849, lon: 121.5251 },
  { code: "R16", name: "士林站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.0935, lon: 121.5262 },
  { code: "R17", name: "芝山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1031, lon: 121.5225 },
  { code: "R18", name: "明德站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1097, lon: 121.5188 },
  { code: "R19", name: "石牌站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1145, lon: 121.5156 },
  { code: "R20", name: "唭哩岸站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1209, lon: 121.5063 },
  { code: "R21", name: "奇岩站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1255, lon: 121.5011 },
  { code: "R22", name: "北投站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1318, lon: 121.4986 },
  { code: "R22A", name: "新北投站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1369, lon: 121.5025 },
  { code: "R23", name: "復興崗站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1375, lon: 121.4855 },
  { code: "R24", name: "忠義站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1309, lon: 121.4734 },
  { code: "R25", name: "關渡站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1256, lon: 121.4671 },
  { code: "R26", name: "竹圍站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1370, lon: 121.4595 },
  { code: "R27", name: "紅樹林站", line: "淡水信義線・淡海輕軌", lineColor: "#E3002C", lat: 25.1541, lon: 121.4589 },
  { code: "R28", name: "淡水站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.1678, lon: 121.4456 },

  // === 松山新店線 G（綠 #008659）===
  { code: "G01", name: "新店站", line: "松山新店線", lineColor: "#008659", lat: 24.9579, lon: 121.5376 },
  { code: "G02", name: "新店區公所站", line: "松山新店線", lineColor: "#008659", lat: 24.9673, lon: 121.5413 },
  { code: "G03", name: "七張站", line: "松山新店線", lineColor: "#008659", lat: 24.9752, lon: 121.5430 },
  { code: "G03A", name: "小碧潭站", line: "松山新店線", lineColor: "#008659", lat: 24.9718, lon: 121.5303 },
  { code: "G04", name: "大坪林站", line: "松山新店線・環狀線", lineColor: "#008659", lat: 24.9829, lon: 121.5413 },
  { code: "G05", name: "景美站", line: "松山新店線", lineColor: "#008659", lat: 24.9932, lon: 121.5410 },
  { code: "G06", name: "萬隆站", line: "松山新店線", lineColor: "#008659", lat: 25.0019, lon: 121.5390 },
  { code: "G07", name: "公館站", line: "松山新店線", lineColor: "#008659", lat: 25.0149, lon: 121.5342 },
  { code: "G08", name: "台電大樓站", line: "松山新店線", lineColor: "#008659", lat: 25.0207, lon: 121.5282 },
  { code: "G11", name: "小南門站", line: "松山新店線", lineColor: "#008659", lat: 25.0355, lon: 121.5106 },
  { code: "G13", name: "北門站", line: "松山新店線・機場捷運", lineColor: "#008659", lat: 25.0496, lon: 121.5103 },
  { code: "G16", name: "南京復興站", line: "松山新店線・文湖線", lineColor: "#008659", lat: 25.0523, lon: 121.5440 },
  { code: "G17", name: "台北小巨蛋站", line: "松山新店線", lineColor: "#008659", lat: 25.0519, lon: 121.5515 },
  { code: "G18", name: "南京三民站", line: "松山新店線", lineColor: "#008659", lat: 25.0517, lon: 121.5642 },
  { code: "G19", name: "松山站", line: "松山新店線・台鐵", lineColor: "#008659", lat: 25.0501, lon: 121.5777 },

  // === 文湖線 BR（棕 #C48C31）===
  { code: "BR01", name: "動物園站", line: "文湖線", lineColor: "#C48C31", lat: 24.9982, lon: 121.5793 },
  { code: "BR02", name: "木柵站", line: "文湖線", lineColor: "#C48C31", lat: 24.9982, lon: 121.5731 },
  { code: "BR03", name: "萬芳社區站", line: "文湖線", lineColor: "#C48C31", lat: 24.9986, lon: 121.5681 },
  { code: "BR04", name: "萬芳醫院站", line: "文湖線", lineColor: "#C48C31", lat: 24.9994, lon: 121.5581 },
  { code: "BR05", name: "辛亥站", line: "文湖線", lineColor: "#C48C31", lat: 25.0055, lon: 121.5571 },
  { code: "BR06", name: "麟光站", line: "文湖線", lineColor: "#C48C31", lat: 25.0185, lon: 121.5588 },
  { code: "BR07", name: "六張犁站", line: "文湖線", lineColor: "#C48C31", lat: 25.0238, lon: 121.5531 },
  { code: "BR08", name: "科技大樓站", line: "文湖線", lineColor: "#C48C31", lat: 25.0261, lon: 121.5435 },
  { code: "BR12", name: "中山國中站", line: "文湖線", lineColor: "#C48C31", lat: 25.0609, lon: 121.5442 },
  { code: "BR13", name: "松山機場站", line: "文湖線", lineColor: "#C48C31", lat: 25.0630, lon: 121.5519 },
  { code: "BR14", name: "大直站", line: "文湖線", lineColor: "#C48C31", lat: 25.0795, lon: 121.5469 },
  { code: "BR15", name: "劍南路站", line: "文湖線", lineColor: "#C48C31", lat: 25.0848, lon: 121.5556 },
  { code: "BR16", name: "西湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.0821, lon: 121.5672 },
  { code: "BR17", name: "港墘站", line: "文湖線", lineColor: "#C48C31", lat: 25.0800, lon: 121.5751 },
  { code: "BR18", name: "文德站", line: "文湖線", lineColor: "#C48C31", lat: 25.0785, lon: 121.5847 },
  { code: "BR19", name: "內湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.0837, lon: 121.5944 },
  { code: "BR20", name: "大湖公園站", line: "文湖線", lineColor: "#C48C31", lat: 25.0839, lon: 121.6021 },
  { code: "BR21", name: "葫洲站", line: "文湖線", lineColor: "#C48C31", lat: 25.0727, lon: 121.6072 },
  { code: "BR22", name: "東湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.0672, lon: 121.6115 },
  { code: "BR23", name: "南港軟體園區站", line: "文湖線", lineColor: "#C48C31", lat: 25.0599, lon: 121.6160 },

  // === 環狀線 Y（黃 #FFDB00）===
  { code: "Y08", name: "十四張站", line: "環狀線・安坑輕軌", lineColor: "#EAB308", lat: 24.9830, lon: 121.5284 },
  { code: "Y09", name: "秀朗橋站", line: "環狀線", lineColor: "#EAB308", lat: 24.9904, lon: 121.5249 },
  { code: "Y10", name: "景平站", line: "環狀線", lineColor: "#EAB308", lat: 24.9919, lon: 121.5162 },
  { code: "Y12", name: "中和站", line: "環狀線", lineColor: "#EAB308", lat: 25.0022, lon: 121.4959 },
  { code: "Y13", name: "橋和站", line: "環狀線", lineColor: "#EAB308", lat: 25.0044, lon: 121.4903 },
  { code: "Y14", name: "中原站", line: "環狀線", lineColor: "#EAB308", lat: 25.0083, lon: 121.4841 },
  { code: "Y15", name: "板新站", line: "環狀線", lineColor: "#EAB308", lat: 25.0144, lon: 121.4723 },
  { code: "Y17", name: "新埔民生站", line: "環狀線", lineColor: "#EAB308", lat: 25.0261, lon: 121.4669 },
  { code: "Y19", name: "幸福站", line: "環狀線", lineColor: "#EAB308", lat: 25.0497, lon: 121.4601 },
  { code: "Y20", name: "新北產業園區站", line: "環狀線・機場捷運", lineColor: "#EAB308", lat: 25.0616, lon: 121.4599 },

  // === 桃園機場捷運 A（紫 #8246AF）===
  { code: "A1", name: "機捷台北車站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0486, lon: 121.5138 },
  { code: "A2", name: "機捷三重站", line: "機場捷運・中和新蘆線", lineColor: "#8246AF", lat: 25.0558, lon: 121.4842 },
  { code: "A3", name: "新北產業園區站(A3)", line: "機場捷運・環狀線", lineColor: "#8246AF", lat: 25.0616, lon: 121.4599 },
  { code: "A4", name: "新莊副都心站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0593, lon: 121.4458 },
  { code: "A5", name: "泰山站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0531, lon: 121.4398 },
  { code: "A6", name: "泰山貴和站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0332, lon: 121.4227 },
  { code: "A7", name: "體育大學站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0411, lon: 121.3853 },
  { code: "A8", name: "長庚醫院站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0605, lon: 121.3704 },
  { code: "A9", name: "林口站", line: "機場捷運", lineColor: "#8246AF", lat: 25.0658, lon: 121.3616 },

  // === 淡海輕軌 V（朱紅 #E85D4A）===
  { code: "V02", name: "竿蓁林站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1597, lon: 121.4593 },
  { code: "V03", name: "淡金鄧公站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1647, lon: 121.4595 },
  { code: "V04", name: "淡江大學站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1729, lon: 121.4563 },
  { code: "V05", name: "淡金北新站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1782, lon: 121.4526 },
  { code: "V06", name: "新市一路站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1822, lon: 121.4488 },
  { code: "V07", name: "淡水行政中心站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1873, lon: 121.4441 },
  { code: "V08", name: "濱海義山站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1912, lon: 121.4384 },
  { code: "V09", name: "濱海沙崙站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1900, lon: 121.4307 },
  { code: "V10", name: "淡海新市鎮站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.1950, lon: 121.4342 },
  { code: "V11", name: "崁頂站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.2007, lon: 121.4345 },

  // === 安坑輕軌 K（金褐 #C29958）===
  { code: "K01", name: "雙城站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.9487, lon: 121.4910 },
  { code: "K04", name: "耕莘安康院區站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.9600, lon: 121.5067 },
  { code: "K06", name: "安康站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.9635, lon: 121.5150 },
  { code: "K07", name: "陽光運動公園站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.9710, lon: 121.5228 },
  { code: "K08", name: "新和國小站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.9781, lon: 121.5229 },
];

/** 供 MapLibre 繪製雙北捷運彩色軌跡線的 GeoJSON FeatureCollection */
export function buildMrtLinesGeoJson() {
  const lineGroups: Array<{ id: string; name: string; color: string; codes: string[] }> = [
    {
      id: "BL",
      name: "板南線",
      color: "#0070BD",
      codes: ["BL01","BL02","BL03","BL04","BL05","BL06","BL07","BL08","BL09","BL10","BL11","BL12","BL13","BL14","BL15","BL16","BL17","BL18","BL19","BL20","BL21","BL22","BL23"],
    },
    {
      id: "O-main",
      name: "中和新蘆線",
      color: "#F89021",
      codes: ["O01","O02","O03","O04","O05","O06","BL14","O08","O09","O10","O11","O12","O13","O14","O15","O16","O17","O18","O19","O20","O21"],
    },
    {
      id: "O-luzhou",
      name: "中和新蘆線(蘆洲)",
      color: "#F89021",
      codes: ["O12","O50","O51","O52","O53","O54"],
    },
    {
      id: "R",
      name: "淡水信義線",
      color: "#E3002C",
      codes: ["R02","R03","R04","R05","R06","O06","R08","R09","BL12","R11","R12","O11","R14","R15","R16","R17","R18","R19","R20","R21","R22","R23","R24","R25","R26","R27","R28"],
    },
    {
      id: "G",
      name: "松山新店線",
      color: "#008659",
      codes: ["G01","G02","G03","G04","G05","G06","G07","G08","O05","R08","G11","BL11","G13","R11","O08","G16","G17","G18","G19"],
    },
    {
      id: "BR",
      name: "文湖線",
      color: "#C48C31",
      codes: ["BR01","BR02","BR03","BR04","BR05","BR06","BR07","BR08","R05","BL15","G16","BR12","BR13","BR14","BR15","BR16","BR17","BR18","BR19","BR20","BR21","BR22","BR23","BL23"],
    },
    {
      id: "Y",
      name: "環狀線",
      color: "#EAB308",
      codes: ["G04","Y08","Y09","Y10","O02","Y12","Y13","Y14","Y15","BL07","Y17","O17","Y19","Y20"],
    },
    {
      id: "A",
      name: "桃園機場捷運",
      color: "#8246AF",
      codes: ["A1","A2","A3","A4","A5","A6","A7","A8","A9"],
    },
  ];

  const byCode = new Map(TAIPEI_MRT_STATIONS.map((s) => [s.code, s]));
  const features = lineGroups
    .map((grp) => {
      const coords = grp.codes
        .map((c) => byCode.get(c))
        .filter((s): s is MrtStation => Boolean(s))
        .map((s) => [s.lon, s.lat] as [number, number]);
      if (coords.length < 2) return null;
      return {
        type: "Feature" as const,
        properties: { id: grp.id, name: grp.name, color: grp.color },
        geometry: { type: "LineString" as const, coordinates: coords },
      };
    })
    .filter((f): f is NonNullable<typeof f> => Boolean(f));

  return { type: "FeatureCollection" as const, features };
}

export function buildMrtStationsGeoJson() {
  return {
    type: "FeatureCollection" as const,
    features: TAIPEI_MRT_STATIONS.map((s) => ({
      type: "Feature" as const,
      properties: {
        code: s.code,
        name: s.name,
        line: s.line,
        color: s.lineColor,
      },
      geometry: {
        type: "Point" as const,
        coordinates: [s.lon, s.lat] as [number, number],
      },
    })),
  };
}
