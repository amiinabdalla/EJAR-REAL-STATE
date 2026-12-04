




"""Tiny translation helper: English (en) and Somali (so)."""

LANGS = ("en", "so")

# key: (English, Somali)
_T = {
    # navigation / layout
    "nav_add": ("Add Property", "Ku dar Liis"),
    "nav_dashboard": ("My Listings", "Liisaskayga"),
    "nav_admin": ("Admin", "Maamul"),
    "nav_login": ("Login", "Gal"),
    "nav_register": ("Register", "Isdiiwaangeli"),
    "nav_logout": ("Logout", "Ka bax"),
    "tagline": ("Verified houses & land across Puntland, Somalia",
                "Guryo iyo dhul la xaqiijiyey oo ku yaal Puntland"),
    "footer_note": ("Map data © OpenStreetMap contributors",
                    "Xogta khariidadda © OpenStreetMap contributors"),

    # filters / home
    "filter_type": ("Type", "Nooca"),
    "filter_category": ("Category", "Qaybta"),
    "filter_area": ("Neighborhood", "Xaafadda"),
    "filter_city": ("City", "Magaalada"),
    "f_city": ("City", "Magaalada"),
    "city_choose": ("Choose a city…", "Dooro magaalo…"),
    "filter_location": ("Location (neighborhood)", "Goobta (xaafadda)"),
    "filter_property_type": ("Property type", "Nooca hantida"),
    "filter_status": ("Rent / Sale", "Kiro / Iib"),
    "filter_q": ("Search", "Raadi"),
    "filter_q_ph": ("Title, description, area…", "Cinwaan, sharaxaad, xaafad…"),
    "filter_min": ("Min price ($)", "Qiimaha ugu hooseeya ($)"),
    "filter_max": ("Max price ($)", "Qiimaha ugu sarreeya ($)"),
    "all": ("All", "Dhammaan"),
    "search": ("Search", "Raadi"),
    "reset": ("Reset", "Dib u celi"),
    "loading": ("Loading…", "Waa la rarayaa…"),
    "found_n": ("{n} properties found", "{n} liis ayaa la helay"),
    "found_1": ("1 property found", "1 liis ayaa la helay"),
    "none_found": ("No properties match your filters.",
                   "Wax liis ah oo ku habboon ma jiraan."),
    "load_error": ("Could not load properties.", "Liisaska lama soo rari karin."),

    # property labels
    "type_Rent": ("For Rent", "Kiro ah"),
    "type_Sale": ("For Sale", "Iib ah"),
    "cat_House": ("House", "Guri"),
    "cat_Land": ("Land", "Dhul"),
    "cat_Apartment": ("Apartment", "Apartment"),
    "cat_Commercial": ("Commercial", "Ganacsi"),
    "per_month": ("/ month", "/ bishii"),
    "verified": ("Verified", "La xaqiijiyey"),
    "contact_wa": ("Contact on WhatsApp", "Kala xiriir WhatsApp"),
    "no_photo": ("No photo", "Sawir ma jiro"),
    "view_details": ("View details", "Eeg faahfaahinta"),
    "wa_message": ("Hello {brand} team, I would like details about property ID:{id}",
                   "Nabad xafiiska {brand}, waxaan rabay faahfaahinta guriga ID:{id}"),
    "wa_owner": ("Contact owner on WhatsApp", "Mulkiilaha WhatsApp kala xiriir"),
    "wa_office": ("Ask the {brand} office", "Weydii xafiiska {brand}"),

    # favorites
    "nav_favorites": ("Saved", "La kaydiyey"),
    "fav_add": ("Save this property", "Kaydi liiskan"),
    "fav_remove": ("Remove from saved", "Ka saar kaydka"),
    "fav_title": ("My saved properties", "Guryaha aan kaydiyey"),
    "fav_empty": ("You have not saved any properties yet. Tap the heart on a listing to save it.",
                  "Weli wax liis ah ma aadan kaydin. Riix qalbiga liiska si aad u kaydiso."),
    "fav_browse": ("Browse properties", "Daawo liisaska"),

    # Google Maps links / embed (listing page)
    "gmaps_open": ("Open in Google Maps", "Ku fur Google Maps"),
    "gmaps_directions": ("Directions", "Jidka u socda"),
    "map_tab_ours": ("Map", "Khariidad"),
    "map_tab_google": ("Google Maps", "Google Maps"),

    # map layers
    "map_osm": ("Street map", "Khariidad waddooyin"),
    "map_hybrid": ("Satellite + names", "Satellite + magacyo"),
    "map_satellite": ("Satellite", "Satellite"),
    "map_google": ("Google Maps", "Google Maps"),
    "map_google_hybrid": ("Google Satellite", "Google Satellite"),

    # photo gallery / upload
    "car_prev": ("Previous photo", "Sawirka hore"),
    "car_next": ("Next photo", "Sawirka xiga"),
    "photos_selected": ("{n} photo(s) selected", "{n} sawir ayaa la doortay"),
    "e_image_big": ("A photo is too big (max 12 MB each).",
                    "Sawir aad buu u weyn yahay (ugu badnaan 12 MB mid kasta)."),

    # detail page
    "back_to_map": ("← Back to map", "← Ku noqo khariidadda"),
    "share": ("Share", "La wadaag"),
    "link_copied": ("Link copied!", "Linkiga waa la koobiyeeyay!"),
    "report": ("Report this listing", "Ka warbixi liiskan"),
    "report_msg": ("Hi, I want to report listing ID #{id}",
                   "Salaan, waxaan rabaa inaan ka warbixiyo liiska ID #{id}"),
    "description": ("Description", "Sharaxaad"),




