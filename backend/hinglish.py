"""Small, conservative grammar for common mixed Hindi/English food requests."""
import re
from dataclasses import dataclass

# Hindi speech recognition can return Devanagari, Latin words or both.
WORDS = dict(pair.split(":") for pair in """
मुझे:mujhe मेरे:mere मेरा:mera लिए:liye एक:ek दो:do तीन:teen चार:chaar पांच:paanch पाँच:paanch
सौ:sau रुपये:rupees रुपए:rupees रूपये:rupees के:ke में:mein अंदर:andar से:se कम:kam तक:tak नीचे:neeche
मिनट:minutes मसाला:masala डोसा:dosa दोसा:dosa इडली:idli सांभर:sambar चाट:chaat पानी:pani पूरी:puri पुरी:puri
पनीर:paneer कढ़ाई:kadai चिकन:chicken बिरयानी:biryani वेज:veg शाकाहारी:veg जैन:jain
तीखा:teekha कुछ:kuch खाना:khana मीठा:meetha दिखाओ:dikhao दिखा:dikha बताओ:batao
चाहिए:chahiye ऑर्डर:order आर्डर:order करो:karo कर:kar देना:dena मंगाओ:mangao
नहीं:nahi मत:mat हाँ:haan हां:haan जी:ji पक्का:pakka कन्फर्म:confirm कंफर्म:confirm
बिना:bina मूंगफली:peanut मूँगफली:peanut दूध:milk अंडा:egg सोया:soy ग्लूटेन:gluten
और:aur है:hai कहाँ:kahan कहां:kahan ट्रैक:track कार्ट:cart इसे:ise इसको:isko
""".split())
NUMBERS = {"ek":1,"do":2,"teen":3,"chaar":4,"char":4,"paanch":5,"panch":5,"chhe":6,"saat":7,"aath":8,"nau":9,"das":10}
YES = {"haan","haan ji","han ji","haan confirm","haan confirm karo","haan order karo","haan kar do","pakka"}
NO = {"nahi","nahin","nahi thanks","abhi nahi","mat karo","order mat karo","nahi mat karo"}
TRACK = {"mera order kahan hai","order kahan hai","mera order kaha hai","order track karo","mera order track karo"}
EXCLUSIONS = r"peanuts?|milk|dairy|soy|egg|gluten|shellfish|tree nuts?"
CUE = r"\b(mujhe|mere liye|chahiye|chaahiye|dikha\w*|batao|bina|karo|kar do|karna|dena|mangao|mangwa|teekha|meetha|andar|neeche|tak|nahi|nahin|mat|kuch|rupey|rupaye|ke niche|se kam|ek|teen|chaar|do kar|mera|kahan|isme|isko|ise)\b"


@dataclass
class Request:
    phrase: str
    constraints: str = ""
    browse: dict | None = None
    portions: tuple | None = None
    quantity: int | None = None
    clarification: str = ""


def parse(text):
    cleaned = text.strip().casefold().rstrip(".!।")
    roman = " ".join(WORDS.get(w,w) for w in cleaned.translate(
        str.maketrans("०१२३४५६७८९","0123456789")).replace(","," ").split())
    if not (re.search(CUE,roman) or re.search(r"[\u0900-\u097f]",text)
            or roman in YES | NO | TRACK):
        return None
    if roman.rstrip("?") in TRACK:
        roman=roman.rstrip("?")
    result = Request(roman)
    if roman in YES | NO | TRACK:
        return result
    if re.search(r"\b(nahi|nahin|mat|cancel|rok|stop)\b",roman):
        result.clarification="Maine koi change nahi kiya. Aap kya karna chahenge?"
        return result
    qty = "|".join(NUMBERS)
    change = re.fullmatch(rf"(?:(?:ise|isko|quantity) )?({qty}|\d+) (?:kar do|karo|kar dena)",roman)
    if change:
        n=change[1]
        result.quantity=NUMBERS[n] if n in NUMBERS else int(n)
        return result

    words = re.sub(rf"\b({qty}) sau\b",lambda m:str(NUMBERS[m[1]]*100),roman)
    words = re.sub(r"\b(moongfali|mungfali|moongphali|mungphali)\b","peanut",words)
    words = re.sub(r"\b(doodh|dudh)\b","milk",words)
    words = re.sub(r"\b(teekha|tikha)\b","spicy",words)
    words = re.sub(r"\b(meetha|mitha)\b","dessert",words)
    words = re.sub(r"\b(dosai|dosas)\b","dosa",words)
    words = re.sub(r"(\d+)\s*(?:minutes?|mins?)(?: ke andar| mein| me)?",r"within \1 minutes",words)
    words = re.sub(r"₹?\s*(\d+)\s*(?:rupees?|rupaye|rupay|rupey|rs)?\s*(?:ke andar|ke neeche|ke niche|se kam|tak|mein|me)\b",r" under \1 ",words)
    words = re.sub(rf"\b(?:bina|without|no) ({EXCLUSIONS})(?: ke)?\b|\b({EXCLUSIONS}) ke bina\b",
                   lambda m:"no "+(m[1] or m[2]),words)
    words = " ".join(words.split())
    result.constraints = words
    if re.search(r"\b(aur|and|ya|or|except|allergy|allergic)\b",words):
        result.clarification="Ek baar mein ek dish aur uske filters bataiye, jaise ‘bina peanut masala dosa dikhao’."
        return result
    order = re.search(r"\b(order|add|chahiye|chaahiye|mangao|mangwa|lao)\b",words)
    show = re.search(r"\b(dikhao|dikha|batao|suggest|show|options|find)\b",words)
    term = re.sub(rf"\bno (?:{EXCLUSIONS})\b|\bwithin \d+ minutes\b|\b(?:under|below|within) ₹?\d+\b"," ",words)
    term = re.sub(r"\b(mujhe|mere liye|please|order|add|kar do|karo|kar dena|dena|dikha do|dikhao|batao|show|find|suggest|options|chahiye|chaahiye|mangao|mangwa do|lao|best|kuch|khana|veg|vegetarian|jain)\b"," ",term)
    term = " ".join(term.strip(" ?").split())
    amount = re.match(rf"^({qty}|\d+) ",term)
    count = 1
    if amount:
        n=amount[1]
        count=NUMBERS[n] if n in NUMBERS else int(n)
        term=term[amount.end():]
    if not 1<=count<=50 or re.search(r"[^\sa-z]",term) or len(term.split())>5:
        result.clarification="Dish aur quantity dobara bataiye. Jaise ‘ek masala dosa order karo’."
    elif order and not show and "?" not in roman and term and term not in {"chaat","chat","dessert"}:
        result.portions=(term+" meal" if term in {"spicy","mild"} else term,count)
    elif term or show:
        result.browse={"dessert":{"cuisine":"Desserts"},"spicy":{"min_spice":4}}.get(term,{"query":term})
    else:
        result.clarification="Kya khana pasand karenge — dosa, chaat ya kuch meetha?"
    return result


def localize(reply, cart, pending, order):
    if order:
        return (f"Simulated order place ho gaya! Total ₹{order['total']} · {order['eta_minutes']} min\n"
                f"Order ID: {order['order_id']}")
    if pending and cart:
        if pending.get("first_approval"):
            return f"Total ₹{cart['total']} hai, ₹2,000 se zyada. Dobara **haan** bolkar confirm karein."
        lines = [f"• {d['quantity']} × {d['name']} — ₹{d['subtotal']}" for d in cart["items"]]
        lines.append(f"Total ₹{cart['total']} · Delivery {cart['eta_minutes']} min mein.")
        lines.append("Simulated order confirm karne ke liye **haan** bhejein.")
        if pending["high"]:
            lines.append("₹2,000 se zyada ke liye do baar confirmation chahiye.")
        return "\n".join(lines)
    if reply.startswith(("I found no matches","I couldn't find")):
        return "Aapke budget aur filters mein koi match nahi mila. Kuch aur try karein?"
    if reply.startswith("I couldn't make"):
        return "Cart change nahi hua. Budget aur preferences check karke phir try karein."
    if reply.startswith("There is no pending"):
        return "Abhi confirm karne ke liye koi order nahi hai."
    if reply.startswith("Okay, I won't"):
        return "Theek hai, order place nahi hua. Cart saved hai."
    return (reply.replace("I found these options:", "Ye options mile:")
            .replace("Chaat options by dish rating:", "Rating ke hisaab se chaat:")
            .replace("Allergen filters use menu labels only.", "Allergen filter menu labels par based hai."))
