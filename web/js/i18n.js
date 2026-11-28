// Interface labels in English, Hindi, Marathi and Gujarati.
// To add a language: add a column to every entry below and a LOCALES entry.
export const LOCALES = { en: 'en-IN', hi: 'hi-IN', mr: 'mr-IN', gu: 'gu-IN' };
export const LANGUAGE_NAMES = { en: 'English', hi: 'हिन्दी', mr: 'मराठी', gu: 'ગુજરાતી' };

const T = {
  // navigation
  home: ['Home', 'होम', 'मुख्यपृष्ठ', 'હોમ'],
  tasks: ['Tasks', 'काम', 'कामे', 'કામ'],
  reminders: ['Reminders', 'रिमाइंडर', 'स्मरणपत्रे', 'રિમાઇન્ડર'],
  calendar: ['Calendar', 'कैलेंडर', 'दिनदर्शिका', 'કૅલેન્ડર'],
  contacts: ['Contacts', 'संपर्क', 'संपर्क', 'સંપર્કો'],
  notes: ['Notes', 'नोट्स', 'नोंदी', 'નોંધો'],
  lists: ['Lists', 'सूचियाँ', 'याद्या', 'યાદીઓ'],
  expenses: ['Expenses', 'खर्च', 'खर्च', 'ખર્ચ'],
  notifications: ['Notifications', 'सूचनाएँ', 'सूचना', 'સૂચનાઓ'],
  memory: ['Memory', 'याददाश्त', 'आठवणी', 'યાદો'],
  automations: ['Automations', 'स्वचालन', 'स्वयंचलन', 'ઑટોમેશન'],
  activity: ['Action history', 'कार्य इतिहास', 'कृती इतिहास', 'કાર્ય ઇતિહાસ'],
  settings: ['Settings', 'सेटिंग्स', 'सेटिंग्ज', 'સેટિંગ્સ'],
  services: ['Connected services', 'जुड़ी सेवाएँ', 'जोडलेल्या सेवा', 'જોડાયેલ સેવાઓ'],
  nav_today: ['TODAY', 'आज', 'आज', 'આજે'],
  nav_space: ['YOUR SPACE', 'आपका स्थान', 'तुमची जागा', 'તમારી જગ્યા'],
  nav_prefs: ['PREFERENCES', 'पसंद', 'प्राधान्ये', 'પસંદગીઓ'],
  tagline: ["Technology learns you", 'तकनीक आपको समझती है', 'तंत्रज्ञान तुम्हाला ओळखते', 'ટેક્નોલોજી તમને સમજે છે'],
  // greetings
  good_morning: ['Good morning', 'सुप्रभात', 'सुप्रभात', 'સુપ્રભાત'],
  good_afternoon: ['Good afternoon', 'नमस्ते', 'नमस्कार', 'નમસ્તે'],
  good_evening: ['Good evening', 'शुभ संध्या', 'शुभ संध्याकाळ', 'શુભ સાંજ'],
  greeting_open: ['You have {n} things open today. We can take them one at a time.', 'आज आपके {n} काम बाकी हैं। एक-एक करके करते हैं।', 'आज तुमची {n} कामे बाकी आहेत. एकेक करून करू.', 'આજે તમારા {n} કામ બાકી છે. એક પછી એક કરીએ.'],
  greeting_clear: ['Your day is clear. Tap the microphone and tell me what you need.', 'आज का दिन खाली है। माइक दबाकर बताइए क्या चाहिए।', 'आजचा दिवस मोकळा आहे. माइक दाबून सांगा काय हवे.', 'આજનો દિવસ ખાલી છે. માઇક દબાવી કહો શું જોઈએ.'],
  // common
  add: ['Add', 'जोड़ें', 'जोडा', 'ઉમેરો'], save: ['Save', 'सहेजें', 'जतन करा', 'સાચવો'], cancel: ['Cancel', 'रद्द करें', 'रद्द करा', 'રદ કરો'],
  edit: ['Edit', 'बदलें', 'बदला', 'ફેરફાર'], delete: ['Delete', 'हटाएँ', 'हटवा', 'કાઢી નાખો'], confirm: ['Confirm', 'पक्का करें', 'खात्री करा', 'ખાતરી કરો'],
  done: ['Done', 'हो गया', 'झाले', 'થઈ ગયું'], snooze: ['Snooze 10 min', '10 मिनट बाद', '10 मिनिटांनी', '10 મિનિટ પછી'],
  call: ['Call', 'कॉल', 'कॉल', 'કૉલ'], message: ['Message', 'संदेश', 'संदेश', 'સંદેશ'], search: ['Search', 'खोजें', 'शोधा', 'શોધો'],
  view_all: ['View all', 'सब देखें', 'सर्व पहा', 'બધું જુઓ'], undo: ['Undo', 'पहले जैसा करें', 'पूर्ववत करा', 'પૂર્વવત્ કરો'],
  important: ['Important', 'ज़रूरी', 'महत्त्वाचे', 'મહત્વનું'], open_items: ['{n} open', '{n} बाकी', '{n} बाकी', '{n} બાકી'],
  no_date: ['No date', 'कोई तारीख नहीं', 'तारीख नाही', 'તારીખ નથી'], today: ['Today', 'आज', 'आज', 'આજે'], tomorrow: ['Tomorrow', 'कल', 'उद्या', 'આવતીકાલે'],
  overdue: ['Overdue', 'देर हो गई', 'उशीर झाला', 'મોડું થયું'], repeats: ['Repeats', 'दोहराता है', 'पुनरावृत्ती', 'પુનરાવર્તન'],
  pinned: ['Pinned', 'होम पर', 'मुख्यपृष्ठावर', 'હોમ પર'], select_hint: ['Tap an item to select it, then talk about “this one”.', 'किसी चीज़ को चुनने के लिए छुएँ, फिर “इसे” कहकर बात करें।', 'निवडण्यासाठी स्पर्श करा, मग “हे” म्हणून बोला.', 'પસંદ કરવા સ્પર્શ કરો, પછી “આ” કહીને વાત કરો.'],
  // home components
  c_today_schedule: ["Today's schedule", 'आज का कार्यक्रम', 'आजचे वेळापत्रक', 'આજનો કાર્યક્રમ'],
  c_reminders: ['Reminders', 'रिमाइंडर', 'स्मरणपत्रे', 'રિમાઇન્ડર'],
  c_tasks: ['Tasks', 'काम', 'कामे', 'કામ'],
  c_contacts: ['Important people', 'ज़रूरी लोग', 'महत्त्वाची माणसे', 'મહત્વના લોકો'],
  c_quick_actions: ['Quick actions', 'जल्दी करें', 'झटपट कृती', 'ઝડપી કામ'],
  c_notifications: ['Notifications', 'सूचनाएँ', 'सूचना', 'સૂચનાઓ'],
  c_stats: ['At a glance', 'एक नज़र में', 'एका दृष्टीक्षेपात', 'એક નજરે'],
  c_notes: ['Recent notes', 'हाल के नोट्स', 'अलीकडील नोंदी', 'તાજેતરની નોંધો'],
  c_shopping_list: ['Shopping list', 'खरीदारी सूची', 'खरेदी यादी', 'ખરીદીની યાદી'],
  c_expenses: ['This month', 'इस महीने का खर्च', 'या महिन्याचा खर्च', 'આ મહિનાનો ખર્ચ'],
  c_calendar_week: ['Next 7 days', 'अगले 7 दिन', 'पुढील 7 दिवस', 'આગામી 7 દિવસ'],
  c_memory: ['Drishti remembers', 'दृष्टि को याद है', 'दृष्टीला आठवते', 'દૃષ્ટિને યાદ છે'],
  c_weather: ['Weather', 'मौसम', 'हवामान', 'હવામાન'],
  stat_today: ['due today', 'आज के', 'आजचे', 'આજના'], stat_people: ['people', 'लोग', 'लोक', 'લોકો'], stat_unread: ['unread', 'अनपढ़ी', 'न वाचलेले', 'ન વાંચેલ'],
  qa_add_task: ['Add a task', 'काम जोड़ें', 'काम जोडा', 'કામ ઉમેરો'], qa_add_reminder: ['Add a reminder', 'रिमाइंडर जोड़ें', 'स्मरणपत्र जोडा', 'રિમાઇન્ડર ઉમેરો'],
  qa_add_contact: ['Add a contact', 'संपर्क जोड़ें', 'संपर्क जोडा', 'સંપર્ક ઉમેરો'], qa_add_note: ['Write a note', 'नोट लिखें', 'नोंद लिहा', 'નોંધ લખો'],
  qa_add_expense: ['Add expense', 'खर्च जोड़ें', 'खर्च जोडा', 'ખર્ચ ઉમેરો'], qa_call_pinned: ['Call family', 'परिवार को कॉल', 'कुटुंबाला कॉल', 'પરિવારને કૉલ'],
  qa_open_calendar: ['Calendar', 'कैलेंडर', 'दिनदर्शिका', 'કૅલેન્ડર'], qa_open_lists: ['Lists', 'सूचियाँ', 'याद्या', 'યાદીઓ'], qa_talk: ['Talk to Drishti', 'दृष्टि से बात करें', 'दृष्टीशी बोला', 'દૃષ્ટિ સાથે વાત કરો'],
  empty_generic: ['Nothing here yet.', 'अभी यहाँ कुछ नहीं है।', 'अजून इथे काही नाही.', 'હજુ અહીં કંઈ નથી.'],
  empty_contacts: ['Pin important people to see them here.', 'ज़रूरी लोगों को यहाँ देखने के लिए पिन करें।', 'महत्त्वाची माणसे इथे दिसण्यासाठी पिन करा.', 'મહત્વના લોકોને અહીં જોવા પિન કરો.'],
  // forms
  f_name: ['Name', 'नाम', 'नाव', 'નામ'], f_name_local: ['Name in your script', 'अपनी लिपि में नाम', 'तुमच्या लिपीत नाव', 'તમારી લિપિમાં નામ'],
  f_phone: ['Phone number', 'फ़ोन नंबर', 'फोन नंबर', 'ફોન નંબર'], f_relationship: ['Relationship (son, doctor…)', 'रिश्ता (बेटा, डॉक्टर…)', 'नाते (मुलगा, डॉक्टर…)', 'સંબંધ (દીકરો, ડૉક્ટર…)'],
  f_nicknames: ['Nicknames (comma separated)', 'उपनाम (कॉमा से अलग)', 'टोपणनावे (स्वल्पविरामाने)', 'ઉપનામ (અલ્પવિરામથી)'], f_pin: ['Show on my home screen', 'होम स्क्रीन पर दिखाएँ', 'मुख्यपृष्ठावर दाखवा', 'હોમ સ્ક્રીન પર બતાવો'],
  f_title: ['What is it?', 'क्या है?', 'काय आहे?', 'શું છે?'], f_date: ['Date', 'तारीख', 'तारीख', 'તારીખ'], f_time: ['Time', 'समय', 'वेळ', 'સમય'],
  f_repeat: ['Repeat', 'दोहराएँ', 'पुन्हा', 'પુનરાવર્તન'], f_importance: ['Importance', 'महत्व', 'महत्त्व', 'મહત્વ'], f_notes: ['Note (optional)', 'नोट (वैकल्पिक)', 'टीप (ऐच्छिक)', 'નોંધ (વૈકલ્પિક)'],
  f_body: ['Note', 'नोट', 'नोंद', 'નોંધ'], f_place: ['Place', 'जगह', 'ठिकाण', 'સ્થળ'], f_amount: ['Amount (₹)', 'रकम (₹)', 'रक्कम (₹)', 'રકમ (₹)'], f_category: ['Category', 'श्रेणी', 'प्रकार', 'પ્રકાર'],
  f_item: ['Item', 'सामान', 'वस्तू', 'વસ્તુ'], f_list: ['List', 'सूची', 'यादी', 'યાદી'], f_remember: ['What should Drishti remember?', 'दृष्टि क्या याद रखे?', 'दृष्टीने काय लक्षात ठेवावे?', 'દૃષ્ટિ શું યાદ રાખે?'],
  f_kind: ['Type', 'प्रकार', 'प्रकार', 'પ્રકાર'], f_priority: ['Priority', 'प्राथमिकता', 'प्राधान्य', 'પ્રાથમિકતા'],
  r_never: ['Never', 'कभी नहीं', 'कधीच नाही', 'ક્યારેય નહીં'], r_daily: ['Every day', 'रोज़', 'दररोज', 'દરરોજ'], r_weekly: ['Every week', 'हर हफ़्ते', 'दर आठवड्याला', 'દર અઠવાડિયે'], r_monthly: ['Every month', 'हर महीने', 'दर महिन्याला', 'દર મહિને'],
  p_low: ['Low', 'कम', 'कमी', 'ઓછું'], p_normal: ['Usual', 'सामान्य', 'सामान्य', 'સામાન્ય'], p_high: ['Important', 'ज़रूरी', 'महत्त्वाचे', 'મહત્વનું'],
  required_title: ['Please fill in the first field.', 'कृपया पहला खाना भरें।', 'कृपया पहिले क्षेत्र भरा.', 'કૃપા કરી પહેલું ખાનું ભરો.'],
  required_time: ['Please choose a date and time.', 'कृपया तारीख और समय चुनें।', 'कृपया तारीख आणि वेळ निवडा.', 'કૃપા કરી તારીખ અને સમય પસંદ કરો.'],
  confirm_delete: ['Delete “{x}”? You can undo this from Action history.', '“{x}” हटाएँ? कार्य इतिहास से वापस ला सकते हैं।', '“{x}” हटवायचे? कृती इतिहासातून परत आणता येईल.', '“{x}” કાઢી નાખવું? કાર્ય ઇતિહાસમાંથી પાછું લાવી શકાય.'],
  saved: ['Saved.', 'सहेज लिया।', 'जतन केले.', 'સાચવ્યું.'],
  // screens
  new_task: ['New task', 'नया काम', 'नवीन काम', 'નવું કામ'], new_reminder: ['New reminder', 'नया रिमाइंडर', 'नवीन स्मरणपत्र', 'નવું રિમાઇન્ડર'],
  new_contact: ['New contact', 'नया संपर्क', 'नवीन संपर्क', 'નવો સંપર્ક'], new_note: ['New note', 'नया नोट', 'नवीन नोंद', 'નવી નોંધ'],
  new_event: ['New appointment', 'नई अपॉइंटमेंट', 'नवीन भेट', 'નવી મુલાકાત'], new_expense: ['New expense', 'नया खर्च', 'नवीन खर्च', 'નવો ખર્ચ'],
  new_memory: ['Remember something', 'कुछ याद रखवाएँ', 'काही लक्षात ठेवा', 'કંઈક યાદ રાખો'], new_rule: ['New automation', 'नया स्वचालन', 'नवीन स्वयंचलन', 'નવું ઑટોમેશન'],
  add_item: ['Add item', 'सामान जोड़ें', 'वस्तू जोडा', 'વસ્તુ ઉમેરો'], clear_done: ['Remove ticked', 'टिक किए हटाएँ', 'टिक केलेल्या काढा', 'ટિક કરેલ કાઢો'],
  appointments: ['Appointments', 'अपॉइंटमेंट', 'भेटी', 'મુલાકાતો'], app_reminder_note: ['These are Drishti reminders (notifications), not your phone’s alarm clock.', 'ये दृष्टि के रिमाइंडर (सूचनाएँ) हैं, फ़ोन का अलार्म नहीं।', 'ही दृष्टीची स्मरणपत्रे (सूचना) आहेत, फोनचा अलार्म नाही.', 'આ દૃષ્ટિના રિમાઇન્ડર (સૂચના) છે, ફોનનું એલાર્મ નહીં.'],
  set_system_alarm: ['Set a phone alarm', 'फ़ोन अलार्म लगाएँ', 'फोन अलार्म लावा', 'ફોન એલાર્મ મૂકો'],
  memory_intro: ['Only things you chose to keep. Change or delete anything.', 'सिर्फ़ वही जो आपने रखना चुना। कुछ भी बदलें या हटाएँ।', 'फक्त तुम्ही ठेवायचे ठरवलेले. काहीही बदला किंवा हटवा.', 'ફક્ત તમે રાખવાનું પસંદ કર્યું તે. કંઈપણ બદલો કે કાઢો.'],
  rules_intro: ['Gentle nudges Drishti sends by itself. Pause or delete any time.', 'दृष्टि खुद से भेजे जाने वाले संकेत। कभी भी रोकें या हटाएँ।', 'दृष्टी स्वतः पाठवणाऱ्या आठवणी. कधीही थांबवा किंवा हटवा.', 'દૃષ્ટિ જાતે મોકલે તે યાદ. ગમે ત્યારે રોકો કે કાઢો.'],
  paused: ['Paused', 'रुका हुआ', 'थांबवले', 'રોકેલ'], active: ['On', 'चालू', 'चालू', 'ચાલુ'],
  history_intro: ['Everything Drishti did, by voice or touch.', 'दृष्टि ने जो कुछ किया, आवाज़ या छूकर।', 'दृष्टीने केलेले सर्व, आवाजाने किंवा स्पर्शाने.', 'દૃષ્ટિએ જે કર્યું તે બધું, અવાજ કે સ્પર્શથી.'],
  mark_all_read: ['Mark all read', 'सब पढ़ा हुआ', 'सर्व वाचले', 'બધું વાંચ્યું'],
  // settings
  s_language: ['Language', 'भाषा', 'भाषा', 'ભાષા'], s_name: ['What should Drishti call you?', 'दृष्टि आपको क्या कहे?', 'दृष्टीने तुम्हाला काय म्हणावे?', 'દૃષ્ટિ તમને શું કહે?'],
  s_city: ['Your city (for weather)', 'आपका शहर (मौसम के लिए)', 'तुमचे शहर (हवामानासाठी)', 'તમારું શહેર (હવામાન માટે)'],
  s_appearance: ['Appearance', 'दिखावट', 'स्वरूप', 'દેખાવ'], s_dark: ['Dark mode', 'डार्क मोड', 'डार्क मोड', 'ડાર્ક મોડ'], s_contrast: ['High contrast', 'ज़्यादा कंट्रास्ट', 'उच्च कॉन्ट्रास्ट', 'ઉચ્ચ કૉન્ટ્રાસ્ટ'],
  s_text: ['Text size', 'अक्षर का आकार', 'अक्षरांचा आकार', 'અક્ષરનું કદ'], s_buttons: ['Button size', 'बटन का आकार', 'बटणांचा आकार', 'બટનનું કદ'], s_simple: ['Simple menu', 'सरल मेनू', 'सोपा मेनू', 'સરળ મેનૂ'],
  s_layout: ['Home layout', 'होम का ढाँचा', 'मुख्यपृष्ठ रचना', 'હોમ રચના'], s_versions: ['Layout history', 'ढाँचे का इतिहास', 'रचनेचा इतिहास', 'રચનાનો ઇતિહાસ'], s_reset: ['Reset layout', 'ढाँचा रीसेट करें', 'रचना पूर्ववत करा', 'રચના રીસેટ કરો'],
  s_restore: ['Restore', 'वापस लाएँ', 'परत आणा', 'પાછું લાવો'], s_proactive: ['Proactive nudges', 'खुद से याद दिलाना', 'स्वतःहून आठवण', 'જાતે યાદ અપાવવું'],
  s_quiet: ['Quiet hours', 'शांत समय', 'शांत वेळ', 'શાંત સમય'], s_speak: ['Read notifications aloud', 'सूचनाएँ बोलकर सुनाएँ', 'सूचना मोठ्याने वाचा', 'સૂચનાઓ બોલીને સંભળાવો'],
  s_memory_consent: ['Let Drishti remember personal details', 'दृष्टि को निजी बातें याद रखने दें', 'दृष्टीला वैयक्तिक गोष्टी लक्षात ठेवू द्या', 'દૃષ્ટિને અંગત વાતો યાદ રાખવા દો'],
  s_permissions: ['Permissions', 'अनुमतियाँ', 'परवानग्या', 'પરવાનગીઓ'], s_perm_device: ['Open phone apps (dialer, SMS, Clock)', 'फ़ोन ऐप खोलना (डायलर, SMS, घड़ी)', 'फोन ॲप उघडणे (डायलर, SMS, घड्याळ)', 'ફોન એપ ખોલવી (ડાયલર, SMS, ઘડિયાળ)'],
  s_perm_network: ['Use internet services (weather)', 'इंटरनेट सेवाएँ (मौसम)', 'इंटरनेट सेवा (हवामान)', 'ઇન્ટરનેટ સેવાઓ (હવામાન)'], s_perm_delete: ['Allow deleting by voice', 'आवाज़ से हटाने दें', 'आवाजाने हटवू द्या', 'અવાજથી કાઢવા દો'],
  s_notifications: ['Phone notifications', 'फ़ोन सूचनाएँ', 'फोन सूचना', 'ફોન સૂચનાઓ'], s_enable_notif: ['Allow notifications', 'सूचनाएँ चालू करें', 'सूचना चालू करा', 'સૂચનાઓ ચાલુ કરો'],
  s_privacy: ['Your data', 'आपका डेटा', 'तुमचा डेटा', 'તમારો ડેટા'], s_export: ['Download my data', 'मेरा डेटा डाउनलोड करें', 'माझा डेटा डाउनलोड करा', 'મારો ડેટા ડાઉનલોડ કરો'], s_wipe: ['Delete all my data', 'मेरा सारा डेटा हटाएँ', 'माझा सर्व डेटा हटवा', 'મારો બધો ડેટા કાઢો'],
  s_voice_help: ['Voice works in Chrome on Android and desktop. Speech recognition is done by your browser; Drishti does not keep audio.', 'आवाज़ Android और कंप्यूटर के Chrome में चलती है। पहचान ब्राउज़र करता है; दृष्टि आवाज़ नहीं रखती।', 'आवाज Android व संगणकावरील Chrome मध्ये चालतो. ओळख ब्राउझर करतो; दृष्टी आवाज ठेवत नाही.', 'અવાજ Android અને કમ્પ્યુટરના Chrome માં ચાલે છે. ઓળખ બ્રાઉઝર કરે છે; દૃષ્ટિ અવાજ રાખતી નથી.'],
  // voice
  v_talk: ['Talk to Drishti', 'दृष्टि से बात करें', 'दृष्टीशी बोला', 'દૃષ્ટિ સાથે વાત કરો'],
  v_idle: ['Ready', 'तैयार', 'तयार', 'તૈયાર'], v_connecting: ['Connecting…', 'जुड़ रहा है…', 'जोडत आहे…', 'જોડાય છે…'], v_listening: ['Listening', 'सुन रही हूँ', 'ऐकत आहे', 'સાંભળું છું'],
  v_processing: ['Thinking…', 'समझ रही हूँ…', 'समजून घेत आहे…', 'સમજું છું…'], v_speaking: ['Speaking', 'बोल रही हूँ', 'बोलत आहे', 'બોલું છું'],
  v_executing: ['Doing it…', 'कर रही हूँ…', 'करत आहे…', 'કરું છું…'], v_awaiting_confirmation: ['Please confirm', 'कृपया पक्का करें', 'कृपया खात्री करा', 'કૃપા કરી ખાતરી કરો'],
  v_error: ['Problem', 'समस्या', 'अडचण', 'સમસ્યા'], v_disconnected: ['Offline', 'ऑफ़लाइन', 'ऑफलाइन', 'ઑફલાઇન'], v_muted: ['Microphone off', 'माइक बंद', 'माइक बंद', 'માઇક બંધ'],
  v_hint: ['Speak naturally. You can keep using the screen.', 'आराम से बोलिए। स्क्रीन चलती रहेगी।', 'सहज बोला. स्क्रीन वापरत राहा.', 'સહજ રીતે બોલો. સ્ક્રીન વાપરતા રહો.'],
  v_type: ['Type instead…', 'या यहाँ लिखें…', 'किंवा इथे लिहा…', 'અથવા અહીં લખો…'], v_send: ['Send', 'भेजें', 'पाठवा', 'મોકલો'],
  v_no_speech: ['Voice input is not available in this browser. You can type below or use the buttons.', 'इस ब्राउज़र में आवाज़ नहीं चलती। नीचे लिखें या बटन दबाएँ।', 'या ब्राउझरमध्ये आवाज चालत नाही. खाली लिहा किंवा बटणे वापरा.', 'આ બ્રાઉઝરમાં અવાજ ચાલતો નથી. નીચે લખો અથવા બટન વાપરો.'],
  v_mic_denied: ['Microphone permission is blocked. Allow it in the browser’s site settings, or type below.', 'माइक की अनुमति बंद है। ब्राउज़र सेटिंग में चालू करें या नीचे लिखें।', 'माइकची परवानगी बंद आहे. ब्राउझर सेटिंगमध्ये चालू करा किंवा खाली लिहा.', 'માઇકની પરવાનગી બંધ છે. બ્રાઉઝર સેટિંગમાં ચાલુ કરો અથવા નીચે લખો.'],
  v_need_https: ['Voice needs a secure (https) address on phones. You can type below.', 'फ़ोन पर आवाज़ के लिए सुरक्षित (https) पता चाहिए। नीचे लिख सकते हैं।', 'फोनवर आवाजासाठी सुरक्षित (https) पत्ता लागतो. खाली लिहू शकता.', 'ફોન પર અવાજ માટે સુરક્ષિત (https) સરનામું જોઈએ. નીચે લખી શકો.'],
  v_repeat_fail: ['I’m having trouble hearing. You can type, or use the buttons on screen.', 'सुनने में दिक्कत हो रही है। लिखकर या बटन से करें।', 'ऐकायला अडचण येत आहे. लिहून किंवा बटणांनी करा.', 'સાંભળવામાં તકલીફ છે. લખીને અથવા બટનથી કરો.'],
  v_ai_off: ['Voice commands are disabled in the server settings.', 'सर्वर सेटिंग्स में वॉइस कमांड बंद हैं।', 'सर्व्हर सेटिंग्जमध्ये आवाजाच्या आज्ञा बंद आहेत.', 'સર્વર સેટિંગ્સમાં વૉઇસ કમાન્ડ બંધ છે.'],
  v_local: ['Try “add a task buy milk” or “open contacts”. Say “help” for more commands.', 'कहें “काम जोड़ो दूध लाना” या “संपर्क खोलो”। और उदाहरणों के लिए “मदद” कहें।', '“काम जोडा दूध आणणे” किंवा “संपर्क उघडा” असे म्हणा. आणखी उदाहरणांसाठी “मदत” म्हणा.', '“કામ ઉમેરો દૂધ લાવવું” અથવા “સંપર્કો ખોલો” કહો. વધુ ઉદાહરણો માટે “મદદ” કહો.'],
  v_offline: ['You’re offline. Saved information is shown; voice and changes need a connection.', 'आप ऑफ़लाइन हैं। सहेजी जानकारी दिख रही है; आवाज़ और बदलाव के लिए इंटरनेट चाहिए।', 'तुम्ही ऑफलाइन आहात. जतन माहिती दिसते; आवाज व बदलांसाठी कनेक्शन लागते.', 'તમે ઑફલાઇન છો. સાચવેલી માહિતી દેખાય છે; અવાજ અને ફેરફાર માટે કનેક્શન જોઈએ.'],
  v_transcript: ['Conversation', 'बातचीत', 'संवाद', 'વાતચીત'], v_mute: ['Mute microphone', 'माइक बंद करें', 'माइक बंद करा', 'માઇક બંધ કરો'], v_stop: ['End conversation', 'बातचीत बंद करें', 'संवाद थांबवा', 'વાતચીત બંધ કરો'],
  queued: ['Saved offline — will sync when back online.', 'ऑफ़लाइन सहेजा — इंटरनेट आने पर भेजा जाएगा।', 'ऑफलाइन जतन — कनेक्शन आल्यावर पाठवले जाईल.', 'ઑફલાઇન સાચવ્યું — કનેક્શન આવતાં મોકલાશે.'],
  // onboarding
  ob_welcome: ['Welcome to Drishti', 'दृष्टि में आपका स्वागत है', 'दृष्टीमध्ये आपले स्वागत', 'દૃષ્ટિમાં આપનું સ્વાગત છે'],
  ob_choose_lang: ['Choose your language. You can say it, or tap it.', 'अपनी भाषा चुनें। बोलकर या छूकर।', 'तुमची भाषा निवडा. बोलून किंवा स्पर्श करून.', 'તમારી ભાષા પસંદ કરો. બોલીને કે સ્પર્શ કરીને.'],
  ob_name_q: ['What should I call you?', 'मैं आपको क्या कहूँ?', 'मी तुम्हाला काय म्हणू?', 'હું તમને શું કહું?'],
  ob_access_q: ['How would you like the screen?', 'स्क्रीन कैसी चाहिए?', 'स्क्रीन कशी हवी?', 'સ્ક્રીન કેવી જોઈએ?'],
  ob_bigger: ['Bigger text and buttons', 'बड़े अक्षर और बटन', 'मोठी अक्षरे व बटणे', 'મોટા અક્ષર અને બટન'], ob_simple: ['Fewer, simpler screens', 'कम और सरल स्क्रीन', 'कमी व सोप्या स्क्रीन', 'ઓછી અને સરળ સ્ક્રીન'],
  ob_contrast: ['Stronger contrast', 'ज़्यादा कंट्रास्ट', 'जास्त कॉन्ट्रास्ट', 'વધુ કૉન્ટ્રાસ્ટ'],
  ob_people_q: ['Who do you call most? (optional)', 'आप सबसे ज़्यादा किसे फ़ोन करते हैं? (वैकल्पिक)', 'तुम्ही सर्वात जास्त कोणाला फोन करता? (ऐच्छिक)', 'તમે સૌથી વધુ કોને ફોન કરો છો? (વૈકલ્પિક)'],
  ob_routine_q: ['Daily help (optional)', 'रोज़ की मदद (वैकल्पिक)', 'रोजची मदत (ऐच्छिक)', 'રોજની મદદ (વૈકલ્પિક)'],
  ob_followup: ['Remind me again if I miss a reminder', 'रिमाइंडर छूट जाए तो फिर याद दिलाएँ', 'स्मरणपत्र चुकले तर पुन्हा आठवण करा', 'રિમાઇન્ડર ચૂકી જાઉં તો ફરી યાદ કરાવો'],
  ob_briefing: ['Tell me my day every morning at', 'हर सुबह मेरा दिन बताएँ, समय', 'दररोज सकाळी माझा दिवस सांगा, वेळ', 'દરરોજ સવારે મારો દિવસ કહો, સમય'],
  ob_next: ['Next', 'आगे', 'पुढे', 'આગળ'], ob_skip: ['Skip', 'छोड़ें', 'वगळा', 'છોડો'], ob_back: ['Back', 'पीछे', 'मागे', 'પાછળ'], ob_finish: ['Create my home screen', 'मेरी होम स्क्रीन बनाएँ', 'माझे मुख्यपृष्ठ तयार करा', 'મારી હોમ સ્ક્રીન બનાવો'],
  ob_later: ['You can change all of this later in Settings, or just ask me.', 'यह सब बाद में सेटिंग्स में बदल सकते हैं, या मुझसे कहें।', 'हे सर्व नंतर सेटिंग्जमध्ये बदलू शकता, किंवा मला सांगा.', 'આ બધું પછી સેટિંગ્સમાં બદલી શકો, અથવા મને કહો.'],
  ob_mic_why: ['To understand your voice, the browser will ask for microphone permission when you tap the microphone.', 'आपकी आवाज़ समझने के लिए, माइक दबाने पर ब्राउज़र अनुमति माँगेगा।', 'तुमचा आवाज समजण्यासाठी, माइक दाबल्यावर ब्राउझर परवानगी मागेल.', 'તમારો અવાજ સમજવા, માઇક દબાવતાં બ્રાઉઝર પરવાનગી માંગશે.'],
};

const IDX = { en: 0, hi: 1, mr: 2, gu: 3 };
let current = 'en';

export function setLang(lang) { current = IDX[lang] !== undefined ? lang : 'en'; document.documentElement.lang = current; }
export function lang() { return current; }
export function locale() { return LOCALES[current]; }
export function t(key, vars = {}) {
  const row = T[key];
  let s = row ? (row[IDX[current]] || row[0]) : key;
  for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
  return s;
}
