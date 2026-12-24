"""A short list of place names, used only to trim ", City" from the end of an employer's name."""

PLACES = {x.strip() for x in """
mumbai, pune, nagpur, nashik, thane, navi mumbai, aurangabad, solapur, kolhapur, delhi, new delhi, noida, greater noida, gurgaon, gurugram, faridabad, ghaziabad, bengaluru, bangalore, mysuru, mysore,
mangaluru, hubli, hyderabad, secunderabad, warangal, vijayawada, visakhapatnam, vizag, chennai, coimbatore, madurai, trichy, tiruchirappalli, salem, kochi, cochin, ernakulam, trivandrum, thiruvananthapuram,
kozhikode, calicut, thrissur, kolkata, howrah, durgapur, siliguri, ahmedabad, surat, vadodara, baroda, rajkot, gandhinagar, jaipur, jodhpur, udaipur, kota, indore, bhopal, gwalior, jabalpur, lucknow, kanpur,
agra, varanasi, allahabad, prayagraj, meerut, chandigarh, mohali, panchkula, ludhiana, amritsar, jalandhar, dehradun, haridwar, patna, ranchi, jamshedpur, dhanbad, bhubaneswar, cuttack, rourkela, raipur,
bhilai, guwahati, shillong, goa, panaji, puducherry, pondicherry, jammu, srinagar, shimla, remote, work from home, india, maharashtra, karnataka, telangana, tamil nadu, kerala, gujarat, rajasthan,
madhya pradesh, uttar pradesh, andhra pradesh, west bengal, punjab, haryana, bihar, jharkhand, odisha, assam, uttarakhand, chhattisgarh, himachal pradesh, london, manchester, leeds, birmingham, bristol,
glasgow, edinburgh, dublin, cardiff, liverpool, paris, berlin, munich, amsterdam, zurich, new york, boston, chicago, austin, dallas, houston, seattle, san francisco, los angeles, san jose, atlanta, denver,
miami, columbus, phoenix, philadelphia, toronto, vancouver, montreal, ottawa, calgary, dubai, abu dhabi, sharjah, doha, riyadh, jeddah, muscat, kuwait, manama, singapore, kuala lumpur, hong kong, sydney,
melbourne, brisbane, perth, auckland, tokyo, usa, uk, uae, united states, united kingdom, canada, australia, germany, qatar, oman, bahrain, texas, california, ontario, ohio, florida, washington, illinois,
georgia, virginia, massachusetts, new jersey, pennsylvania
""".split(",")}
