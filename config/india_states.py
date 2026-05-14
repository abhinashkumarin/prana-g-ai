# config/india_states.py
# Complete India states, districts, cities with coordinates
# Used by location_api.py and agristack_ingestion.py

INDIA_STATES = {
    "Andhra Pradesh": {
        "capital": "Amaravati",
        "major_cities": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati", "Kurnool"],
        "districts": 26,
        "area_km2": 162975,
        "lat_range": (12.6, 19.9),
        "lon_range": (76.7, 84.8),
        "agri_zones": ["coastal", "delta", "rayalaseema"],
        "main_crops": ["rice", "cotton", "tobacco", "groundnut", "sugarcane"],
    },
    "Arunachal Pradesh": {
        "capital": "Itanagar",
        "major_cities": ["Itanagar", "Naharlagun", "Pasighat", "Tezpur"],
        "districts": 26,
        "area_km2": 83743,
        "lat_range": (26.6, 29.5),
        "lon_range": (91.5, 97.4),
        "agri_zones": ["himalayan", "subtropical"],
        "main_crops": ["rice", "maize", "millet", "orange", "ginger"],
    },
    "Assam": {
        "capital": "Dispur",
        "major_cities": ["Guwahati", "Silchar", "Dibrugarh", "Jorhat", "Tezpur"],
        "districts": 35,
        "area_km2": 78438,
        "lat_range": (24.1, 28.2),
        "lon_range": (89.7, 96.1),
        "agri_zones": ["brahmaputra_valley", "barak_valley", "hills"],
        "main_crops": ["tea", "rice", "jute", "sugarcane", "pulses"],
    },
    "Bihar": {
        "capital": "Patna",
        "major_cities": ["Patna", "Gaya", "Muzaffarpur", "Bhagalpur", "Purnia"],
        "districts": 38,
        "area_km2": 94163,
        "lat_range": (24.2, 27.5),
        "lon_range": (83.3, 88.3),
        "agri_zones": ["gangetic_plain", "plateau"],
        "main_crops": ["rice", "wheat", "maize", "sugarcane", "lentil"],
    },
    "Chhattisgarh": {
        "capital": "Raipur",
        "major_cities": ["Raipur", "Bhilai", "Korba", "Bilaspur", "Durg"],
        "districts": 33,
        "area_km2": 135192,
        "lat_range": (17.8, 24.1),
        "lon_range": (80.2, 84.4),
        "agri_zones": ["northern_hills", "chhattisgarh_plain", "bastar_plateau"],
        "main_crops": ["rice", "wheat", "jowar", "soybean", "sugarcane"],
    },
    "Goa": {
        "capital": "Panaji",
        "major_cities": ["Panaji", "Margao", "Vasco da Gama", "Mapusa"],
        "districts": 2,
        "area_km2": 3702,
        "lat_range": (14.9, 15.8),
        "lon_range": (73.7, 74.3),
        "agri_zones": ["coastal", "ghat"],
        "main_crops": ["rice", "coconut", "cashew", "areca", "sugarcane"],
    },
    "Gujarat": {
        "capital": "Gandhinagar",
        "major_cities": ["Ahmedabad", "Surat", "Vadodara", "Rajkot", "Bhavnagar"],
        "districts": 33,
        "area_km2": 196024,
        "lat_range": (20.1, 24.7),
        "lon_range": (68.2, 74.5),
        "agri_zones": ["north_gujarat", "south_gujarat", "saurashtra", "kutch"],
        "main_crops": ["groundnut", "cotton", "wheat", "rice", "tobacco", "cumin"],
    },
    "Haryana": {
        "capital": "Chandigarh",
        "major_cities": ["Gurugram", "Faridabad", "Rohtak", "Hisar", "Panipat"],
        "districts": 22,
        "area_km2": 44212,
        "lat_range": (27.7, 30.9),
        "lon_range": (74.5, 77.6),
        "agri_zones": ["kharif_zone", "rabi_zone", "mixed"],
        "main_crops": ["wheat", "rice", "sugarcane", "cotton", "bajra", "mustard"],
    },
    "Himachal Pradesh": {
        "capital": "Shimla",
        "major_cities": ["Shimla", "Dharamsala", "Solan", "Mandi", "Kullu"],
        "districts": 12,
        "area_km2": 55673,
        "lat_range": (30.4, 33.2),
        "lon_range": (75.6, 79.1),
        "agri_zones": ["sub_mountain", "low_hill", "mid_hill", "high_hill", "alpine"],
        "main_crops": ["apple", "maize", "wheat", "potato", "peas", "ginger"],
    },
    "Jharkhand": {
        "capital": "Ranchi",
        "major_cities": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro", "Deoghar"],
        "districts": 24,
        "area_km2": 79716,
        "lat_range": (21.9, 25.3),
        "lon_range": (83.3, 87.9),
        "agri_zones": ["northern_plateau", "south_east_plateau", "western"],
        "main_crops": ["rice", "wheat", "maize", "pulses", "oilseeds"],
    },
    "Karnataka": {
        "capital": "Bengaluru",
        "major_cities": ["Bengaluru", "Mysuru", "Hubli", "Mangaluru", "Belagavi"],
        "districts": 31,
        "area_km2": 191791,
        "lat_range": (11.6, 18.5),
        "lon_range": (74.1, 78.6),
        "agri_zones": ["coastal", "malnad", "northern_dry", "southern_dry"],
        "main_crops": ["ragi", "jowar", "cotton", "sugarcane", "coffee", "rice"],
    },
    "Kerala": {
        "capital": "Thiruvananthapuram",
        "major_cities": ["Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kollam"],
        "districts": 14,
        "area_km2": 38852,
        "lat_range": (8.2, 12.8),
        "lon_range": (74.9, 77.4),
        "agri_zones": ["highland", "midland", "lowland"],
        "main_crops": ["coconut", "rubber", "tea", "coffee", "cardamom", "rice"],
    },
    "Madhya Pradesh": {
        "capital": "Bhopal",
        "major_cities": ["Indore", "Bhopal", "Gwalior", "Jabalpur", "Ujjain"],
        "districts": 55,
        "area_km2": 308252,
        "lat_range": (21.1, 26.9),
        "lon_range": (74.0, 82.8),
        "agri_zones": ["malwa", "chambal", "vindhya", "mahakaushal", "bundelkhand"],
        "main_crops": ["soybean", "wheat", "gram", "jowar", "maize", "cotton"],
    },
    "Maharashtra": {
        "capital": "Mumbai",
        "major_cities": ["Mumbai", "Pune", "Nagpur", "Nashik", "Aurangabad"],
        "districts": 36,
        "area_km2": 307713,
        "lat_range": (15.6, 22.0),
        "lon_range": (72.6, 80.9),
        "agri_zones": ["konkan", "western_ghats", "madhya_maharashtra", "marathwada", "vidarbha"],
        "main_crops": ["sugarcane", "cotton", "soybean", "jowar", "rice", "onion"],
    },
    "Manipur": {
        "capital": "Imphal",
        "major_cities": ["Imphal", "Thoubal", "Churachandpur", "Bishnupur"],
        "districts": 16,
        "area_km2": 22327,
        "lat_range": (23.8, 25.7),
        "lon_range": (93.0, 94.8),
        "agri_zones": ["valley", "hills"],
        "main_crops": ["rice", "maize", "potato", "vegetable", "sugarcane"],
    },
    "Meghalaya": {
        "capital": "Shillong",
        "major_cities": ["Shillong", "Tura", "Nongstoin", "Baghmara"],
        "districts": 12,
        "area_km2": 22429,
        "lat_range": (25.0, 26.1),
        "lon_range": (89.8, 92.8),
        "agri_zones": ["khasi_hills", "jaintia_hills", "garo_hills"],
        "main_crops": ["rice", "maize", "potato", "ginger", "pineapple", "turmeric"],
    },
    "Mizoram": {
        "capital": "Aizawl",
        "major_cities": ["Aizawl", "Lunglei", "Saiha", "Champhai"],
        "districts": 11,
        "area_km2": 21081,
        "lat_range": (21.9, 24.5),
        "lon_range": (92.2, 93.4),
        "agri_zones": ["northern", "central", "southern"],
        "main_crops": ["rice", "maize", "mustard", "ginger", "turmeric"],
    },
    "Nagaland": {
        "capital": "Kohima",
        "major_cities": ["Kohima", "Dimapur", "Mokokchung", "Wokha"],
        "districts": 16,
        "area_km2": 16579,
        "lat_range": (25.2, 27.0),
        "lon_range": (93.3, 95.3),
        "agri_zones": ["valley", "hills"],
        "main_crops": ["rice", "maize", "millet", "sugarcane", "potato"],
    },
    "Odisha": {
        "capital": "Bhubaneswar",
        "major_cities": ["Bhubaneswar", "Cuttack", "Rourkela", "Berhampur", "Sambalpur"],
        "districts": 30,
        "area_km2": 155707,
        "lat_range": (17.8, 22.6),
        "lon_range": (81.4, 87.5),
        "agri_zones": ["northern", "central", "southern", "coastal"],
        "main_crops": ["rice", "wheat", "pulses", "oilseeds", "jute", "cotton"],
    },
    "Punjab": {
        "capital": "Chandigarh",
        "major_cities": ["Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Bathinda"],
        "districts": 23,
        "area_km2": 50362,
        "lat_range": (29.5, 32.5),
        "lon_range": (73.9, 76.9),
        "agri_zones": ["sub_mountain", "central_plain", "southwestern"],
        "main_crops": ["wheat", "rice", "cotton", "sugarcane", "maize", "potato"],
    },
    "Rajasthan": {
        "capital": "Jaipur",
        "major_cities": ["Jaipur", "Jodhpur", "Kota", "Bikaner", "Ajmer", "Udaipur"],
        "districts": 50,
        "area_km2": 342239,
        "lat_range": (23.0, 30.2),
        "lon_range": (69.5, 78.3),
        "agri_zones": ["arid_western", "semi_arid", "sub_humid_eastern"],
        "main_crops": ["bajra", "wheat", "mustard", "jowar", "gram", "groundnut"],
        "soil_types": ["sandy", "sandy_loam", "loam", "clay_loam"],
        "water_sources": ["canal", "groundwater", "rainfed"],
    },
    "Sikkim": {
        "capital": "Gangtok",
        "major_cities": ["Gangtok", "Namchi", "Gyalshing", "Mangan"],
        "districts": 6,
        "area_km2": 7096,
        "lat_range": (27.1, 28.1),
        "lon_range": (88.0, 88.9),
        "agri_zones": ["lower", "middle", "upper"],
        "main_crops": ["rice", "maize", "cardamom", "ginger", "orange"],
    },
    "Tamil Nadu": {
        "capital": "Chennai",
        "major_cities": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem"],
        "districts": 38,
        "area_km2": 130058,
        "lat_range": (8.1, 13.6),
        "lon_range": (76.2, 80.4),
        "agri_zones": ["cauvery_delta", "north_eastern", "western", "southern"],
        "main_crops": ["rice", "sugarcane", "groundnut", "cotton", "banana", "coconut"],
    },
    "Telangana": {
        "capital": "Hyderabad",
        "major_cities": ["Hyderabad", "Warangal", "Nizamabad", "Karimnagar", "Ramagundam"],
        "districts": 33,
        "area_km2": 112077,
        "lat_range": (15.8, 19.9),
        "lon_range": (77.2, 81.3),
        "agri_zones": ["northern_telangana", "southern_telangana"],
        "main_crops": ["rice", "cotton", "maize", "soybean", "turmeric", "chilli"],
    },
    "Tripura": {
        "capital": "Agartala",
        "major_cities": ["Agartala", "Dharmanagar", "Udaipur", "Kailasahar"],
        "districts": 8,
        "area_km2": 10486,
        "lat_range": (22.9, 24.6),
        "lon_range": (91.2, 92.3),
        "agri_zones": ["western_valley", "eastern_hill"],
        "main_crops": ["rice", "jute", "potato", "vegetable", "pineapple"],
    },
    "Uttar Pradesh": {
        "capital": "Lucknow",
        "major_cities": ["Lucknow", "Kanpur", "Agra", "Varanasi", "Allahabad", "Meerut"],
        "districts": 75,
        "area_km2": 240928,
        "lat_range": (23.9, 30.4),
        "lon_range": (77.1, 84.7),
        "agri_zones": ["western", "central", "bundelkhand", "vindhyan", "eastern"],
        "main_crops": ["sugarcane", "wheat", "rice", "potato", "mentha", "pulses"],
    },
    "Uttarakhand": {
        "capital": "Dehradun",
        "major_cities": ["Dehradun", "Haridwar", "Roorkee", "Haldwani", "Rishikesh"],
        "districts": 13,
        "area_km2": 53483,
        "lat_range": (28.7, 31.5),
        "lon_range": (77.6, 81.1),
        "agri_zones": ["tarai_bhabar", "bhabar", "siwalik", "mid_himalaya", "high_himalaya"],
        "main_crops": ["wheat", "rice", "mandua", "jhangora", "potato", "vegetables"],
    },
    "West Bengal": {
        "capital": "Kolkata",
        "major_cities": ["Kolkata", "Howrah", "Durgapur", "Asansol", "Siliguri"],
        "districts": 23,
        "area_km2": 88752,
        "lat_range": (21.6, 27.2),
        "lon_range": (85.8, 89.9),
        "agri_zones": ["north_bengal", "gangetic_plain", "rarh", "coastal"],
        "main_crops": ["rice", "jute", "potato", "wheat", "sugarcane", "tea"],
    },
    # Union Territories
    "Delhi": {
        "capital": "New Delhi",
        "major_cities": ["Delhi", "Noida", "Gurugram", "Ghaziabad", "Faridabad"],
        "districts": 11,
        "area_km2": 1484,
        "lat_range": (28.4, 28.9),
        "lon_range": (76.8, 77.4),
        "agri_zones": ["urban_fringe"],
        "main_crops": ["wheat", "rice", "vegetables"],
    },
    "Jammu and Kashmir": {
        "capital": "Srinagar (Summer), Jammu (Winter)",
        "major_cities": ["Srinagar", "Jammu", "Anantnag", "Sopore", "Baramulla"],
        "districts": 20,
        "area_km2": 42241,
        "lat_range": (32.3, 37.0),
        "lon_range": (73.7, 80.3),
        "agri_zones": ["jammu_plains", "valley", "high_altitude"],
        "main_crops": ["rice", "wheat", "maize", "apple", "saffron", "cherry"],
    },
    "Ladakh": {
        "capital": "Leh",
        "major_cities": ["Leh", "Kargil"],
        "districts": 2,
        "area_km2": 59146,
        "lat_range": (32.2, 35.9),
        "lon_range": (75.0, 80.0),
        "agri_zones": ["high_altitude_arid"],
        "main_crops": ["barley", "wheat", "peas", "buckwheat", "apricot"],
    },
    "Chandigarh": {
        "capital": "Chandigarh",
        "major_cities": ["Chandigarh"],
        "districts": 1,
        "area_km2": 114,
        "lat_range": (30.6, 30.8),
        "lon_range": (76.7, 76.9),
        "agri_zones": ["urban"],
        "main_crops": [],
    },
    "Andaman and Nicobar Islands": {
        "capital": "Port Blair",
        "major_cities": ["Port Blair"],
        "districts": 3,
        "area_km2": 8249,
        "lat_range": (6.7, 13.7),
        "lon_range": (92.2, 93.9),
        "agri_zones": ["tropical_island"],
        "main_crops": ["coconut", "rice", "areca", "spices"],
    },
    "Lakshadweep": {
        "capital": "Kavaratti",
        "major_cities": ["Kavaratti"],
        "districts": 1,
        "area_km2": 32,
        "lat_range": (8.0, 12.3),
        "lon_range": (71.7, 74.1),
        "agri_zones": ["atoll_island"],
        "main_crops": ["coconut"],
    },
    "Puducherry": {
        "capital": "Puducherry",
        "major_cities": ["Puducherry", "Karaikal", "Mahe", "Yanam"],
        "districts": 4,
        "area_km2": 479,
        "lat_range": (10.8, 12.1),
        "lon_range": (76.8, 80.3),
        "agri_zones": ["coastal"],
        "main_crops": ["rice", "groundnut", "sugarcane"],
    },
    "Dadra and Nagar Haveli and Daman and Diu": {
        "capital": "Daman",
        "major_cities": ["Silvassa", "Daman", "Diu"],
        "districts": 3,
        "area_km2": 603,
        "lat_range": (20.3, 20.5),
        "lon_range": (72.8, 73.1),
        "agri_zones": ["coastal"],
        "main_crops": ["rice", "wheat", "pulses"],
    },
}

# All cities with lat/lon for location_api.py
INDIA_CITIES_COORDS: list[tuple[str, str, float, float]] = [
    # (city, state, lat, lon)
    ("Delhi",               "Delhi",                  28.6139, 77.2090),
    ("Mumbai",              "Maharashtra",            19.0760, 72.8777),
    ("Bengaluru",           "Karnataka",              12.9716, 77.5946),
    ("Hyderabad",           "Telangana",              17.3850, 78.4867),
    ("Chennai",             "Tamil Nadu",             13.0827, 80.2707),
    ("Kolkata",             "West Bengal",            22.5726, 88.3639),
    ("Ahmedabad",           "Gujarat",                23.0225, 72.5714),
    ("Pune",                "Maharashtra",            18.5204, 73.8567),
    ("Jaipur",              "Rajasthan",              26.9124, 75.7873),
    ("Jodhpur",             "Rajasthan",              26.2389, 73.0243),
    ("Lucknow",             "Uttar Pradesh",          26.8467, 80.9462),
    ("Kanpur",              "Uttar Pradesh",          26.4499, 80.3319),
    ("Nagpur",              "Maharashtra",            21.1458, 79.0882),
    ("Indore",              "Madhya Pradesh",         22.7196, 75.8577),
    ("Bhopal",              "Madhya Pradesh",         23.2599, 77.4126),
    ("Patna",               "Bihar",                  25.5941, 85.1376),
    ("Varanasi",            "Uttar Pradesh",          25.3176, 82.9739),
    ("Agra",                "Uttar Pradesh",          27.1767, 78.0081),
    ("Ludhiana",            "Punjab",                 30.9010, 75.8573),
    ("Amritsar",            "Punjab",                 31.6340, 74.8723),
    ("Chandigarh",          "Chandigarh",             30.7333, 76.7794),
    ("Surat",               "Gujarat",                21.1702, 72.8311),
    ("Vadodara",            "Gujarat",                22.3072, 73.1812),
    ("Rajkot",              "Gujarat",                22.3039, 70.8022),
    ("Coimbatore",          "Tamil Nadu",             11.0168, 76.9558),
    ("Madurai",             "Tamil Nadu",              9.9252, 78.1198),
    ("Visakhapatnam",       "Andhra Pradesh",         17.6868, 83.2185),
    ("Kochi",               "Kerala",                  9.9312, 76.2673),
    ("Thiruvananthapuram",  "Kerala",                  8.5241, 76.9366),
    ("Bhubaneswar",         "Odisha",                 20.2961, 85.8245),
    ("Guwahati",            "Assam",                  26.1445, 91.7362),
    ("Dehradun",            "Uttarakhand",            30.3165, 78.0322),
    ("Shimla",              "Himachal Pradesh",       31.1048, 77.1734),
    ("Srinagar",            "Jammu and Kashmir",      34.0837, 74.7973),
    ("Jammu",               "Jammu and Kashmir",      32.7266, 74.8570),
    ("Raipur",              "Chhattisgarh",           21.2514, 81.6296),
    ("Ranchi",              "Jharkhand",              23.3441, 85.3096),
    ("Jamshedpur",          "Jharkhand",              22.8046, 86.2029),
    ("Jabalpur",            "Madhya Pradesh",         23.1815, 79.9864),
    ("Gwalior",             "Madhya Pradesh",         26.2183, 78.1828),
    ("Bikaner",             "Rajasthan",              28.0229, 73.3119),
    ("Udaipur",             "Rajasthan",              24.5854, 73.7125),
    ("Kota",                "Rajasthan",              25.2138, 75.8648),
    ("Ajmer",               "Rajasthan",              26.4499, 74.6399),
    ("Barmer",              "Rajasthan",              25.7463, 71.3936),
    ("Sri Ganganagar",      "Rajasthan",              29.9038, 73.8772),
    ("Allahabad",           "Uttar Pradesh",          25.4358, 81.8463),
    ("Meerut",              "Uttar Pradesh",          28.9845, 77.7064),
    ("Ghaziabad",           "Uttar Pradesh",          28.6692, 77.4538),
    ("Noida",               "Uttar Pradesh",          28.5355, 77.3910),
    ("Faridabad",           "Haryana",                28.4089, 77.3178),
    ("Gurugram",            "Haryana",                28.4595, 77.0266),
    ("Rohtak",              "Haryana",                28.8955, 76.6066),
    ("Hisar",               "Haryana",                29.1492, 75.7217),
    ("Karnal",              "Haryana",                29.6857, 76.9905),
    ("Panipat",             "Haryana",                29.3909, 76.9635),
    ("Patiala",             "Punjab",                 30.3398, 76.3869),
    ("Bathinda",            "Punjab",                 30.2110, 74.9455),
    ("Jalandhar",           "Punjab",                 31.3260, 75.5762),
    ("Leh",                 "Ladakh",                 34.1526, 77.5771),
    ("Imphal",              "Manipur",                24.8170, 93.9368),
    ("Kohima",              "Nagaland",               25.6751, 94.1086),
    ("Gangtok",             "Sikkim",                 27.3314, 88.6138),
    ("Itanagar",            "Arunachal Pradesh",      27.0844, 93.6053),
    ("Shillong",            "Meghalaya",              25.5788, 91.8933),
    ("Aizawl",              "Mizoram",                23.7307, 92.7173),
    ("Agartala",            "Tripura",                23.8315, 91.2868),
    ("Panaji",              "Goa",                    15.4909, 73.8278),
    ("Margao",              "Goa",                    15.2832, 74.0000),
    ("Mangaluru",           "Karnataka",              12.9141, 74.8560),
    ("Mysuru",              "Karnataka",              12.2958, 76.6394),
    ("Hubballi",            "Karnataka",              15.3647, 75.1240),
    ("Belagavi",            "Karnataka",              15.8497, 74.4977),
    ("Vijayawada",          "Andhra Pradesh",         16.5062, 80.6480),
    ("Guntur",              "Andhra Pradesh",         16.3067, 80.4365),
    ("Tirupati",            "Andhra Pradesh",         13.6288, 79.4192),
    ("Warangal",            "Telangana",              17.9689, 79.5941),
    ("Nizamabad",           "Telangana",              18.6725, 78.0940),
    ("Karimnagar",          "Telangana",              18.4386, 79.1288),
    ("Tiruchirappalli",     "Tamil Nadu",             10.7905, 78.7047),
    ("Salem",               "Tamil Nadu",             11.6643, 78.1460),
    ("Tirunelveli",         "Tamil Nadu",              8.7139, 77.7567),
    ("Kottayam",            "Kerala",                  9.5916, 76.5222),
    ("Kozhikode",           "Kerala",                 11.2588, 75.7804),
    ("Thrissur",            "Kerala",                 10.5276, 76.2144),
    ("Cuttack",             "Odisha",                 20.4625, 85.8828),
    ("Berhampur",           "Odisha",                 19.3149, 84.7941),
    ("Rourkela",            "Odisha",                 22.2604, 84.8536),
    ("Durgapur",            "West Bengal",            23.4800, 87.3199),
    ("Asansol",             "West Bengal",            23.6739, 86.9524),
    ("Siliguri",            "West Bengal",            26.7271, 88.3953),
    ("Dhanbad",             "Jharkhand",              23.7957, 86.4304),
    ("Bokaro",              "Jharkhand",              23.6693, 86.1511),
    ("Port Blair",          "Andaman and Nicobar Islands", 11.6234, 92.7265),
    ("Silvassa",            "Dadra and Nagar Haveli and Daman and Diu", 20.2766, 73.0149),
    ("Daman",               "Dadra and Nagar Haveli and Daman and Diu", 20.3974, 72.8328),
    ("Puducherry",          "Puducherry",             11.9416, 79.8083),
    ("Kavaratti",           "Lakshadweep",             10.5626, 72.6369),
    ("Dispur",              "Assam",                  26.1445, 91.7362),
]

# Soil types in India with properties
INDIA_SOIL_TYPES = {
    "alluvial": {
        "regions": ["Punjab", "Haryana", "Uttar Pradesh", "Bihar", "West Bengal"],
        "ph_range": (6.5, 8.0),
        "organic_carbon": "medium",
        "texture": "loam to clay loam",
        "suitability": ["wheat", "rice", "sugarcane", "vegetables"],
    },
    "black_regur": {
        "regions": ["Maharashtra", "Gujarat", "Madhya Pradesh", "Karnataka", "Andhra Pradesh"],
        "ph_range": (7.0, 8.5),
        "organic_carbon": "medium",
        "texture": "clay",
        "suitability": ["cotton", "jowar", "wheat", "groundnut"],
    },
    "red_yellow": {
        "regions": ["Tamil Nadu", "Andhra Pradesh", "Odisha", "Chhattisgarh"],
        "ph_range": (5.5, 7.0),
        "organic_carbon": "low",
        "texture": "sandy loam to clay",
        "suitability": ["groundnut", "ragi", "jowar", "rice"],
    },
    "laterite": {
        "regions": ["Kerala", "Karnataka", "Odisha", "West Bengal"],
        "ph_range": (4.5, 6.0),
        "organic_carbon": "low",
        "texture": "gravel with clay",
        "suitability": ["cashew", "coconut", "rubber", "coffee"],
    },
    "arid_desert": {
        "regions": ["Rajasthan", "Gujarat"],
        "ph_range": (7.5, 9.0),
        "organic_carbon": "very low",
        "texture": "sandy",
        "suitability": ["bajra", "jowar", "cluster bean"],
    },
    "saline_alkaline": {
        "regions": ["Rajasthan", "Haryana", "Uttar Pradesh", "Punjab"],
        "ph_range": (8.5, 10.0),
        "organic_carbon": "very low",
        "texture": "clay to sandy clay",
        "suitability": ["salt tolerant crops only"],
    },
    "peaty_marshy": {
        "regions": ["Kerala", "West Bengal", "Odisha"],
        "ph_range": (3.5, 5.5),
        "organic_carbon": "very high",
        "texture": "peat",
        "suitability": ["rice"],
    },
    "forest_mountain": {
        "regions": ["Himachal Pradesh", "Uttarakhand", "Sikkim", "Northeast"],
        "ph_range": (5.0, 7.0),
        "organic_carbon": "high",
        "texture": "sandy loam",
        "suitability": ["apple", "potato", "vegetables", "tea"],
    },
}

# Climate zones of India
INDIA_CLIMATE_ZONES = {
    "tropical_wet": {
        "states": ["Kerala", "Goa", "coastal Karnataka"],
        "annual_rainfall_mm": (2000, 5000),
        "temp_range_c": (22, 34),
        "humidity_range_pct": (70, 95),
    },
    "tropical_dry": {
        "states": ["Tamil Nadu (south)", "Andhra Pradesh"],
        "annual_rainfall_mm": (500, 1500),
        "temp_range_c": (20, 40),
        "humidity_range_pct": (40, 80),
    },
    "semi_arid": {
        "states": ["Karnataka", "Maharashtra", "Gujarat"],
        "annual_rainfall_mm": (300, 750),
        "temp_range_c": (15, 42),
        "humidity_range_pct": (30, 70),
    },
    "arid": {
        "states": ["Rajasthan (west)", "Gujarat (Kutch)"],
        "annual_rainfall_mm": (100, 350),
        "temp_range_c": (10, 52),
        "humidity_range_pct": (10, 40),
    },
    "humid_subtropical": {
        "states": ["Punjab", "Haryana", "Uttar Pradesh", "Bihar"],
        "annual_rainfall_mm": (700, 1200),
        "temp_range_c": (5, 45),
        "humidity_range_pct": (40, 80),
    },
    "highland": {
        "states": ["Himachal Pradesh", "Uttarakhand", "J&K", "Ladakh"],
        "annual_rainfall_mm": (200, 2000),
        "temp_range_c": (-30, 30),
        "humidity_range_pct": (20, 80),
    },
    "tropical_humid": {
        "states": ["Assam", "Northeast", "West Bengal", "Odisha"],
        "annual_rainfall_mm": (1500, 4000),
        "temp_range_c": (15, 35),
        "humidity_range_pct": (60, 90),
    },
}


def get_state_info(state_name: str) -> dict:
    """Return complete info for a state."""
    return INDIA_STATES.get(state_name, {})


def get_cities_in_state(state_name: str) -> list[tuple[str, float, float]]:
    """Return list of (city, lat, lon) for a state."""
    return [
        (city, lat, lon)
        for city, state, lat, lon in INDIA_CITIES_COORDS
        if state == state_name
    ]


def nearest_city(lat: float, lon: float) -> tuple[str, str, float]:
    """Find nearest city to (lat, lon). Returns (city, state, distance_km)."""
    import math

    def haversine(lat1, lon1, lat2, lon2):
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) *
             math.cos(math.radians(lat2)) *
             math.sin(dlon / 2) ** 2)
        return R * 2 * math.asin(math.sqrt(a))

    best_city, best_state, best_dist = "Unknown", "India", 9999.0
    for city, state, clat, clon in INDIA_CITIES_COORDS:
        d = haversine(lat, lon, clat, clon)
        if d < best_dist:
            best_dist, best_city, best_state = d, city, state
    return best_city, best_state, round(best_dist, 1)


def get_soil_type_for_state(state_name: str) -> list[str]:
    """Return dominant soil types for a state."""
    soil_types = []
    for soil_type, info in INDIA_SOIL_TYPES.items():
        for region in info["regions"]:
            if state_name.lower() in region.lower() or region.lower() in state_name.lower():
                soil_types.append(soil_type)
    return soil_types or ["alluvial"]


def get_climate_zone(state_name: str) -> str:
    """Return climate zone for a state."""
    for zone, info in INDIA_CLIMATE_ZONES.items():
        for s in info["states"]:
            if state_name.lower() in s.lower() or s.lower() in state_name.lower():
                return zone
    return "humid_subtropical"


if __name__ == "__main__":
    # Test
    city, state, dist = nearest_city(26.2389, 73.0243)
    print(f"Nearest to Jodhpur coords: {city}, {state} ({dist} km)")

    soils = get_soil_type_for_state("Rajasthan")
    print(f"Rajasthan soil types: {soils}")

    zone = get_climate_zone("Rajasthan")
    print(f"Rajasthan climate zone: {zone}")

    print(f"\nTotal states/UTs: {len(INDIA_STATES)}")
    print(f"Total cities with coords: {len(INDIA_CITIES_COORDS)}")