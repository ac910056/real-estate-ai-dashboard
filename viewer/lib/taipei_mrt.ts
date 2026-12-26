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
  { code: "BL01", name: "頂埔站", line: "板南線", lineColor: "#0070BD", lat: 24.959734, lon: 121.419477 },
  { code: "BL02", name: "永寧站", line: "板南線", lineColor: "#0070BD", lat: 24.966872, lon: 121.436270 },
  { code: "BL03", name: "土城站", line: "板南線", lineColor: "#0070BD", lat: 24.973182, lon: 121.444391 },
  { code: "BL04", name: "海山站", line: "板南線", lineColor: "#0070BD", lat: 24.985318, lon: 121.448786 },
  { code: "BL05", name: "亞東醫院站", line: "板南線", lineColor: "#0070BD", lat: 24.997522, lon: 121.452363 },
  { code: "BL06", name: "府中站", line: "板南線", lineColor: "#0070BD", lat: 25.008770, lon: 121.459280 },
  { code: "BL07", name: "板橋站", line: "板南線・環狀線", lineColor: "#0070BD", lat: 25.014499, lon: 121.462992 },
  { code: "BL08", name: "新埔站", line: "板南線", lineColor: "#0070BD", lat: 25.023460, lon: 121.468306 },
  { code: "BL09", name: "江子翠站", line: "板南線", lineColor: "#0070BD", lat: 25.030424, lon: 121.472778 },
  { code: "BL10", name: "龍山寺站", line: "板南線", lineColor: "#0070BD", lat: 25.035284, lon: 121.499581 },
  { code: "BL11", name: "西門站", line: "板南線・松山新店線", lineColor: "#0070BD", lat: 25.042713, lon: 121.508608 },
  { code: "BL12", name: "台北車站", line: "板南線・淡水信義線", lineColor: "#0070BD", lat: 25.046243, lon: 121.517475 },
  { code: "BL13", name: "善導寺站", line: "板南線", lineColor: "#0070BD", lat: 25.044762, lon: 121.523423 },
  { code: "BL14", name: "忠孝新生站", line: "板南線・中和新蘆線", lineColor: "#0070BD", lat: 25.042290, lon: 121.532838 },
  { code: "BL15", name: "忠孝復興站", line: "板南線・文湖線", lineColor: "#0070BD", lat: 25.041541, lon: 121.543771 },
  { code: "BL16", name: "忠孝敦化站", line: "板南線", lineColor: "#0070BD", lat: 25.041509, lon: 121.549479 },
  { code: "BL17", name: "國父紀念館站", line: "板南線", lineColor: "#0070BD", lat: 25.041342, lon: 121.557392 },
  { code: "BL18", name: "市政府站", line: "板南線", lineColor: "#0070BD", lat: 25.041128, lon: 121.566100 },
  { code: "BL19", name: "永春站", line: "板南線", lineColor: "#0070BD", lat: 25.040876, lon: 121.575705 },
  { code: "BL20", name: "後山埤站", line: "板南線", lineColor: "#0070BD", lat: 25.044741, lon: 121.582322 },
  { code: "BL21", name: "昆陽站", line: "板南線", lineColor: "#0070BD", lat: 25.050490, lon: 121.593316 },
  { code: "BL22", name: "南港站", line: "板南線・高鐵・台鐵", lineColor: "#0070BD", lat: 25.052090, lon: 121.607192 },
  { code: "BL23", name: "南港展覽館站", line: "板南線・文湖線", lineColor: "#0070BD", lat: 25.054569, lon: 121.617219 },

  // === 中和新蘆線 O（橘 #F89021）===
  { code: "O01", name: "南勢角站", line: "中和新蘆線", lineColor: "#F89021", lat: 24.990026, lon: 121.508852 },
  { code: "O02", name: "景安站", line: "中和新蘆線・環狀線", lineColor: "#F89021", lat: 24.993786, lon: 121.505046 },
  { code: "O03", name: "永安市場站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.002410, lon: 121.510900 },
  { code: "O04", name: "頂溪站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.013601, lon: 121.515472 },
  { code: "O05", name: "古亭站", line: "中和新蘆線・松山新店線", lineColor: "#F89021", lat: 25.026715, lon: 121.522722 },
  { code: "O06", name: "東門站", line: "中和新蘆線・淡水信義線", lineColor: "#F89021", lat: 25.033842, lon: 121.529258 },
  { code: "O08", name: "松江南京站", line: "中和新蘆線・松山新店線", lineColor: "#F89021", lat: 25.052014, lon: 121.533036 },
  { code: "O09", name: "行天宮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.059413, lon: 121.533162 },
  { code: "O10", name: "中山國小站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.062674, lon: 121.526598 },
  { code: "O11", name: "民權西路站", line: "中和新蘆線・淡水信義線", lineColor: "#F89021", lat: 25.062851, lon: 121.519403 },
  { code: "O12", name: "大橋頭站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.063198, lon: 121.512694 },
  { code: "O13", name: "台北橋站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.063178, lon: 121.500551 },
  { code: "O14", name: "菜寮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.060268, lon: 121.492105 },
  { code: "O15", name: "三重站", line: "中和新蘆線・機場捷運", lineColor: "#F89021", lat: 25.055978, lon: 121.485377 },
  { code: "O16", name: "先嗇宮站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.046428, lon: 121.471681 },
  { code: "O17", name: "頭前庄站", line: "中和新蘆線・環狀線", lineColor: "#F89021", lat: 25.039501, lon: 121.461387 },
  { code: "O18", name: "新莊站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.036333, lon: 121.453359 },
  { code: "O19", name: "輔大站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.032722, lon: 121.435275 },
  { code: "O20", name: "丹鳳站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.028926, lon: 121.422657 },
  { code: "O21", name: "迴龍站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.022079, lon: 121.411902 },
  // 蘆洲支線
  { code: "O50", name: "三重國小站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.070003, lon: 121.497300 },
  { code: "O51", name: "三和國中站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.076814, lon: 121.486378 },
  { code: "O52", name: "徐匯中學站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.080336, lon: 121.480227 },
  { code: "O53", name: "三民高中站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.085505, lon: 121.473299 },
  { code: "O54", name: "蘆洲站", line: "中和新蘆線", lineColor: "#F89021", lat: 25.091278, lon: 121.465104 },

  // === 淡水信義線 R（紅 #E3002C）===
  { code: "R02", name: "象山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.032868, lon: 121.569758 },
  { code: "R03", name: "台北101/世貿站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.032979, lon: 121.562445 },
  { code: "R04", name: "信義安和站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.033130, lon: 121.552733 },
  { code: "R05", name: "大安站", line: "淡水信義線・文湖線", lineColor: "#E3002C", lat: 25.033329, lon: 121.543555 },
  { code: "R06", name: "大安森林公園站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.033562, lon: 121.535279 },
  { code: "R08", name: "中正紀念堂站", line: "淡水信義線・松山新店線", lineColor: "#E3002C", lat: 25.033696, lon: 121.517545 },
  { code: "R09", name: "台大醫院站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.041646, lon: 121.516181 },
  { code: "R11", name: "中山站", line: "淡水信義線・松山新店線", lineColor: "#E3002C", lat: 25.052626, lon: 121.520391 },
  { code: "R12", name: "雙連站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.057632, lon: 121.520699 },
  { code: "R14", name: "圓山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.071417, lon: 121.520136 },
  { code: "R15", name: "劍潭站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.084291, lon: 121.524981 },
  { code: "R16", name: "士林站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.093495, lon: 121.526247 },
  { code: "R17", name: "芝山站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.103003, lon: 121.522520 },
  { code: "R18", name: "明德站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.109859, lon: 121.518769 },
  { code: "R19", name: "石牌站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.114607, lon: 121.515523 },
  { code: "R20", name: "唭哩岸站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.120905, lon: 121.506130 },
  { code: "R21", name: "奇岩站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.125603, lon: 121.501137 },
  { code: "R22", name: "北投站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.131931, lon: 121.498593 },
  { code: "R22A", name: "新北投站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.136964, lon: 121.503169 },
  { code: "R23", name: "復興崗站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.137490, lon: 121.485498 },
  { code: "R24", name: "忠義站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.130951, lon: 121.473374 },
  { code: "R25", name: "關渡站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.125701, lon: 121.467142 },
  { code: "R26", name: "竹圍站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.136973, lon: 121.459510 },
  { code: "R27", name: "紅樹林站", line: "淡水信義線・淡海輕軌", lineColor: "#E3002C", lat: 25.154409, lon: 121.458832 },
  { code: "R28", name: "淡水站", line: "淡水信義線", lineColor: "#E3002C", lat: 25.167783, lon: 121.445574 },

  // === 松山新店線 G（綠 #008659）===
  { code: "G01", name: "新店站", line: "松山新店線", lineColor: "#008659", lat: 24.958067, lon: 121.537631 },
  { code: "G02", name: "新店區公所站", line: "松山新店線", lineColor: "#008659", lat: 24.967386, lon: 121.541351 },
  { code: "G03", name: "七張站", line: "松山新店線", lineColor: "#008659", lat: 24.975022, lon: 121.542920 },
  { code: "G03A", name: "小碧潭站", line: "松山新店線", lineColor: "#008659", lat: 24.971770, lon: 121.530599 },
  { code: "G04", name: "大坪林站", line: "松山新店線・環狀線", lineColor: "#008659", lat: 24.982930, lon: 121.541329 },
  { code: "G05", name: "景美站", line: "松山新店線", lineColor: "#008659", lat: 24.992712, lon: 121.540706 },
  { code: "G06", name: "萬隆站", line: "松山新店線", lineColor: "#008659", lat: 25.001903, lon: 121.539023 },
  { code: "G07", name: "公館站", line: "松山新店線", lineColor: "#008659", lat: 25.014917, lon: 121.534264 },
  { code: "G08", name: "台電大樓站", line: "松山新店線", lineColor: "#008659", lat: 25.020669, lon: 121.528208 },
  { code: "G11", name: "小南門站", line: "松山新店線", lineColor: "#008659", lat: 25.035901, lon: 121.510806 },
  { code: "G13", name: "北門站", line: "松山新店線・機場捷運", lineColor: "#008659", lat: 25.049399, lon: 121.510329 },
  { code: "G16", name: "南京復興站", line: "松山新店線・文湖線", lineColor: "#008659", lat: 25.051836, lon: 121.543965 },
  { code: "G17", name: "台北小巨蛋站", line: "松山新店線", lineColor: "#008659", lat: 25.051686, lon: 121.551499 },
  { code: "G18", name: "南京三民站", line: "松山新店線", lineColor: "#008659", lat: 25.051428, lon: 121.564306 },
  { code: "G19", name: "松山站", line: "松山新店線・台鐵", lineColor: "#008659", lat: 25.050071, lon: 121.577474 },

  // === 文湖線 BR（棕 #C48C31）===
  { code: "BR01", name: "動物園站", line: "文湖線", lineColor: "#C48C31", lat: 24.998317, lon: 121.579448 },
  { code: "BR02", name: "木柵站", line: "文湖線", lineColor: "#C48C31", lat: 24.998246, lon: 121.573183 },
  { code: "BR03", name: "萬芳社區站", line: "文湖線", lineColor: "#C48C31", lat: 24.998609, lon: 121.568123 },
  { code: "BR04", name: "萬芳醫院站", line: "文湖線", lineColor: "#C48C31", lat: 24.999431, lon: 121.558138 },
  { code: "BR05", name: "辛亥站", line: "文湖線", lineColor: "#C48C31", lat: 25.005481, lon: 121.557060 },
  { code: "BR06", name: "麟光站", line: "文湖線", lineColor: "#C48C31", lat: 25.018439, lon: 121.558905 },
  { code: "BR07", name: "六張犁站", line: "文湖線", lineColor: "#C48C31", lat: 25.023818, lon: 121.553121 },
  { code: "BR08", name: "科技大樓站", line: "文湖線", lineColor: "#C48C31", lat: 25.026101, lon: 121.543460 },
  { code: "BR12", name: "中山國中站", line: "文湖線", lineColor: "#C48C31", lat: 25.060687, lon: 121.544202 },
  { code: "BR13", name: "松山機場站", line: "文湖線", lineColor: "#C48C31", lat: 25.063086, lon: 121.551614 },
  { code: "BR14", name: "大直站", line: "文湖線", lineColor: "#C48C31", lat: 25.079865, lon: 121.547440 },
  { code: "BR15", name: "劍南路站", line: "文湖線", lineColor: "#C48C31", lat: 25.084849, lon: 121.555653 },
  { code: "BR16", name: "西湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.082192, lon: 121.567316 },
  { code: "BR17", name: "港墘站", line: "文湖線", lineColor: "#C48C31", lat: 25.080073, lon: 121.575203 },
  { code: "BR18", name: "文德站", line: "文湖線", lineColor: "#C48C31", lat: 25.078556, lon: 121.584942 },
  { code: "BR19", name: "內湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.083497, lon: 121.594189 },
  { code: "BR20", name: "大湖公園站", line: "文湖線", lineColor: "#C48C31", lat: 25.083761, lon: 121.602341 },
  { code: "BR21", name: "葫洲站", line: "文湖線", lineColor: "#C48C31", lat: 25.072639, lon: 121.607363 },
  { code: "BR22", name: "東湖站", line: "文湖線", lineColor: "#C48C31", lat: 25.067420, lon: 121.611610 },
  { code: "BR23", name: "南港軟體園區站", line: "文湖線", lineColor: "#C48C31", lat: 25.059946, lon: 121.615897 },

  // === 環狀線 Y（黃 #FFDB00）===
  { code: "Y08", name: "十四張站", line: "環狀線・安坑輕軌", lineColor: "#EAB308", lat: 24.984470, lon: 121.527589 },
  { code: "Y09", name: "秀朗橋站", line: "環狀線", lineColor: "#EAB308", lat: 24.990331, lon: 121.524901 },
  { code: "Y10", name: "景平站", line: "環狀線", lineColor: "#EAB308", lat: 24.992150, lon: 121.516173 },
  { code: "Y12", name: "中和站", line: "環狀線", lineColor: "#EAB308", lat: 25.002317, lon: 121.495850 },
  { code: "Y13", name: "橋和站", line: "環狀線", lineColor: "#EAB308", lat: 25.004604, lon: 121.490246 },
  { code: "Y14", name: "中原站", line: "環狀線", lineColor: "#EAB308", lat: 25.008178, lon: 121.484274 },
  { code: "Y15", name: "板新站", line: "環狀線", lineColor: "#EAB308", lat: 25.014531, lon: 121.472418 },
  { code: "Y17", name: "新埔民生站", line: "環狀線", lineColor: "#EAB308", lat: 25.026127, lon: 121.466666 },
  { code: "Y19", name: "幸福站", line: "環狀線", lineColor: "#EAB308", lat: 25.049989, lon: 121.459967 },
  { code: "Y20", name: "新北產業園區站", line: "環狀線・機場捷運", lineColor: "#EAB308", lat: 25.061269, lon: 121.459809 },

  // === 桃園機場捷運 A（紫 #8246AF）===
  { code: "A1", name: "機捷台北車站", line: "機場捷運", lineColor: "#8246AF", lat: 25.048704, lon: 121.514345 },
  { code: "A2", name: "機捷三重站", line: "機場捷運・中和新蘆線", lineColor: "#8246AF", lat: 25.054664, lon: 121.482813 },
  { code: "A3", name: "新北產業園區站(A3)", line: "機場捷運・環狀線", lineColor: "#8246AF", lat: 25.061706, lon: 121.458941 },
  { code: "A4", name: "新莊副都心站", line: "機場捷運", lineColor: "#8246AF", lat: 25.059210, lon: 121.445789 },
  { code: "A5", name: "泰山站", line: "機場捷運", lineColor: "#8246AF", lat: 25.053265, lon: 121.439552 },
  { code: "A6", name: "泰山貴和站", line: "機場捷運", lineColor: "#8246AF", lat: 25.033345, lon: 121.422963 },
  { code: "A7", name: "體育大學站", line: "機場捷運", lineColor: "#8246AF", lat: 25.041332, lon: 121.385408 },
  { code: "A8", name: "長庚醫院站", line: "機場捷運", lineColor: "#8246AF", lat: 25.060474, lon: 121.370796 },
  { code: "A9", name: "林口站", line: "機場捷運", lineColor: "#8246AF", lat: 25.065785, lon: 121.361437 },

  // === 淡海輕軌 V（朱紅 #E85D4A）===
  { code: "V02", name: "竿蓁林站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.162182, lon: 121.456225 },
  { code: "V03", name: "淡金鄧公站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.169304, lon: 121.460826 },
  { code: "V04", name: "淡江大學站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.177076, lon: 121.455977 },
  { code: "V05", name: "淡金北新站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.181214, lon: 121.452165 },
  { code: "V06", name: "新市一路站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.183898, lon: 121.448123 },
  { code: "V07", name: "淡水行政中心站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.188953, lon: 121.444504 },
  { code: "V08", name: "濱海義山站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.189718, lon: 121.437372 },
  { code: "V09", name: "濱海沙崙站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.190465, lon: 121.431635 },
  { code: "V10", name: "淡海新市鎮站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.195655, lon: 121.432475 },
  { code: "V11", name: "崁頂站", line: "淡海輕軌", lineColor: "#E85D4A", lat: 25.200950, lon: 121.434621 },

  // === 安坑輕軌 K（金褐 #C29958）===
  { code: "K01", name: "雙城站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.946325, lon: 121.489661 },
  { code: "K04", name: "耕莘安康院區站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.954474, lon: 121.504692 },
  { code: "K06", name: "安康站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.965158, lon: 121.517299 },
  { code: "K07", name: "陽光運動公園站", line: "安坑輕軌", lineColor: "#C29958", lat: 24.972309, lon: 121.519511 },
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
