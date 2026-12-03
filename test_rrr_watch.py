"""Offline tests for rrr_watch.check() using fake HTML. Run: python test_rrr_watch.py"""
from rrr_watch import check

NOT_SHOWING = "<h1>RRR</h1><p>Not Currently Showing</p>"

def page(*blocks):
    return "<main>" + "".join(blocks) + "</main>"

def movie(slug, title, purchases=()):
    links = "".join(f'<a href="/purchase/{p}/">Fri 7:00pm</a>' for p in purchases)
    return (f'<div class="movie"><a href="/movies/{slug}/"><img></a>'
            f'<h2><a href="/movies/{slug}/">{title}</a></h2>{links}</div>')

# 1. Not listed -> no email
e, s = check(page(movie("elf", "Elf", ["e1"])), NOT_SHOWING, {})
assert e == [] and s["rrr_listed"] is False, (e, s)

# 2. Listed with tickets -> ticket email; other movies' links ignored
cs = page(movie("elf", "Elf", ["e1"]), movie("rrr", "RRR", ["r1", "r2"]), movie("hook", "Hook", ["h1"]))
e, s = check(cs, NOT_SHOWING, s)
assert len(e) == 1 and "tickets" in e[0][0], e
assert s["current_purchase_links"] == [
    "https://vidiotsfoundation.org/purchase/r1/", "https://vidiotsfoundation.org/purchase/r2/"], s

# 3. Same showtimes next run -> no repeat email
e, s = check(cs, NOT_SHOWING, s)
assert e == [], e

# 4. A new showtime added -> email for just that one
cs2 = page(movie("rrr", "RRR", ["r1", "r2", "r3"]))
e, s = check(cs2, NOT_SHOWING, s)
assert len(e) == 1 and "r3" in e[0][1] and "r1" not in e[0][1], e

# 5. Listed without tickets -> one heads-up only
e, s = check(page(movie("rrr", "RRR")), NOT_SHOWING, {})
assert len(e) == 1 and "appeared" in e[0][0], e
e, s = check(page(movie("rrr", "RRR")), NOT_SHOWING, s)
assert e == [], e

# 6. Tickets only on movie page -> email
mp = '<h1>RRR</h1><a href="https://vidiotsfoundation.org/purchase/x9/">Sat 8pm</a>'
e, s = check(page(), mp, {})
assert len(e) == 1 and "x9" in e[0][1], e

print("All tests passed.")
