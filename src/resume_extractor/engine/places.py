"""Names of places and spoken languages. Used to trim ", City" from the end of an employer's name, and by Quick mode to find where a person lives."""


def _set(s: str) -> set[str]:
    return {" ".join(x.split()) for x in s.split(",") if x.strip()}


CITIES = _set("""
mumbai, pune, nagpur, nashik, nasik, thane, navi mumbai, aurangabad, chhatrapati sambhajinagar, solapur, kolhapur, sangli, satara, ahmednagar, jalgaon, akola, amravati, latur, nanded, kalyan, dombivli, vasai, virar, panvel,
pimpri, chinchwad, pimpri chinchwad, ratnagiri, delhi, new delhi, noida, greater noida, gurgaon, gurugram, faridabad, ghaziabad, sonipat, panipat, karnal, rohtak, hisar, ambala, bengaluru, bangalore, mysuru, mysore,
mangaluru, mangalore, hubli, hubballi, dharwad, belagavi, belgaum, davangere, ballari, bellary, shimoga, shivamogga, tumkur, udupi, manipal, gulbarga, kalaburagi, hyderabad, secunderabad, warangal, karimnagar, nizamabad,
khammam, vijayawada, visakhapatnam, vizag, guntur, tirupati, nellore, kurnool, rajahmundry, kakinada, anantapur, chennai, coimbatore, madurai, trichy, tiruchirappalli, salem, erode, tiruppur, vellore, tirunelveli, thanjavur,
hosur, nagercoil, dindigul, kochi, cochin, ernakulam, trivandrum, thiruvananthapuram, kozhikode, calicut, thrissur, kollam, kottayam, palakkad, kannur, alappuzha, malappuram, kolkata, howrah, durgapur, siliguri, asansol,
kharagpur, haldia, ahmedabad, surat, vadodara, baroda, rajkot, gandhinagar, bhavnagar, jamnagar, anand, vapi, bharuch, ankleshwar, jaipur, jodhpur, udaipur, kota, ajmer, bikaner, alwar, bhilwara, indore, bhopal, gwalior,
jabalpur, ujjain, sagar, rewa, lucknow, kanpur, agra, varanasi, allahabad, prayagraj, meerut, bareilly, aligarh, moradabad, gorakhpur, jhansi, mathura, saharanpur, chandigarh, mohali, panchkula, ludhiana, amritsar, jalandhar,
patiala, bathinda, dehradun, haridwar, roorkee, haldwani, rishikesh, patna, gaya, muzaffarpur, bhagalpur, ranchi, jamshedpur, dhanbad, bokaro, bhubaneswar, cuttack, rourkela, sambalpur, puri, raipur, bhilai, bilaspur, durg,
guwahati, dibrugarh, silchar, jorhat, shillong, imphal, agartala, aizawl, kohima, itanagar, gangtok, panaji, panjim, margao, vasco, puducherry, pondicherry, jammu, srinagar, shimla, solan, port blair, silvassa, daman,
london, manchester, leeds, birmingham, bristol, glasgow, edinburgh, dublin, cardiff, liverpool, sheffield, nottingham, leicester, belfast, reading, oxford, cambridge, southampton, newcastle, paris, berlin, munich, hamburg,
frankfurt, cologne, stuttgart, amsterdam, rotterdam, brussels, zurich, geneva, vienna, madrid, barcelona, lisbon, rome, milan, stockholm, oslo, copenhagen, helsinki, warsaw, prague, budapest, new york, boston, chicago, austin,
dallas, houston, seattle, san francisco, los angeles, san jose, san diego, atlanta, denver, miami, columbus, phoenix, philadelphia, detroit, charlotte, raleigh, tampa, orlando, minneapolis, nashville, portland, baltimore,
pittsburgh, cleveland, cincinnati, kansas city, st. louis, las vegas, sacramento, indianapolis, jersey city, irving, plano, toronto, vancouver, montreal, ottawa, calgary, edmonton, mississauga, brampton, winnipeg, dubai,
abu dhabi, sharjah, ajman, doha, riyadh, jeddah, dammam, muscat, kuwait city, manama, singapore, kuala lumpur, hong kong, sydney, melbourne, brisbane, perth, adelaide, canberra, auckland, wellington, tokyo, osaka, seoul,
bangkok, jakarta, manila, colombo, dhaka, kathmandu, karachi, lahore, islamabad, nairobi, lagos, johannesburg, cape town, cairo
""")
REGIONS = _set("""
goa, maharashtra, karnataka, telangana, tamil nadu, tamilnadu, kerala, gujarat, rajasthan, madhya pradesh, uttar pradesh, andhra pradesh, west bengal, punjab, haryana, bihar, jharkhand, odisha, orissa, assam, uttarakhand,
chhattisgarh, himachal pradesh, u.p, m.p, a.p, h.p, w.b, jammu and kashmir, jammu & kashmir, meghalaya, manipur, tripura, mizoram, nagaland, arunachal pradesh, sikkim, ladakh, texas, california, ontario, ohio, florida, washington, illinois, georgia,
virginia, massachusetts, new jersey, pennsylvania, michigan, north carolina, south carolina, arizona, colorado, minnesota, missouri, tennessee, indiana, maryland, wisconsin, oregon, connecticut, nevada, utah, iowa, kansas,
kentucky, louisiana, alabama, oklahoma, british columbia, alberta, quebec, manitoba, new south wales, victoria, queensland
""")
COUNTRIES = _set("""
india, usa, us, uk, uae, united states, united kingdom, england, scotland, wales, ireland, canada, australia, new zealand, germany, france, netherlands, qatar, oman, bahrain, kuwait, saudi arabia, united arab emirates, malaysia,
sri lanka, nepal, bangladesh, japan, china, remote, work from home
""")
PLACES = CITIES | REGIONS | COUNTRIES

US_CODES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())
HUMAN = set("english hindi marathi tamil telugu kannada malayalam gujarati bengali punjabi urdu odia oriya assamese konkani sindhi kashmiri nepali sanskrit bhojpuri tulu french german "
            "spanish portuguese italian dutch russian chinese mandarin cantonese japanese korean arabic persian farsi turkish polish greek hebrew swedish norwegian danish finnish thai "
            "vietnamese indonesian malay tagalog filipino swahili ukrainian romanian czech hungarian sinhala burmese pashto".split())
