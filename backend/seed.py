from datetime import timedelta
from sqlalchemy import select
from .models import User, Dish, Recipe, Slot, Launch, Permission, Interest, Cost, now
from .db import save


def seed(db):
    if db.scalar(select(User.id)):
        return
    db.info["actor"] = "seed"
    def account(role, name):
        return save(db, User(role=role, name=name)).id

    students = [account("student", name) for name in ["Aanya Rao", "Ishaan Shah", "Meera Roy"]]
    source = account("source", "Nani’s Rasoi")
    host = account("host", "Campus Kitchen")
    account("ops", "Exchange Ops")
    t = now()
    slots = []
    for hour in (7, 13):
        start = (t + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)
        slots.append(save(db, Slot(host=host, starts=start, ends=start+timedelta(hours=2), capacity=30)).id)
    data = [
        ("Hyderabadi Dum Biryani", "450 g · Serves 1", "Milk, cashews", "biryani",
         "Saffron rice, tender chicken and crisp fried onions, slow-cooked dum style.",
         "Layer marinated chicken with parboiled basmati. Seal and cook on low heat. Finish with mint and fried onions."),
        ("Paneer Kathi Roll", "2 rolls · 320 g", "Milk, wheat", "roll",
         "Charred paneer, tangy pickled onions and mint chutney in flaky parathas.",
         "Griddle spiced paneer and peppers. Warm the parathas, add mint chutney and onions, then roll tightly.")
    ]
    recipes, costs, permissions = [], [], []
    for i, (name, portion, allergens, art, description, document) in enumerate(data):
        dish = save(db, Dish(source=source, name=name, portion=portion, allergens=allergens,
                             art=art, description=description)).id
        recipes.append(save(db, Recipe(dish=dish, document=document, status="APPROVED", version=1)).id)
        save(db, Recipe(dish=dish, document=document + " Pack the chutney or raita separately.", version=2))
        permissions.append(save(db, Permission(dish=dish, host=host, version=1, scope="North Campus",
            starts=t-timedelta(days=14), ends=t+timedelta(days=-1 if i else 30), royalty_bps=500)).id)
        costs.append(save(db, Cost(host=host, dish=dish, ingredients=3800, packaging=900, labour=1400,
                                   wastage=400, setup=0, expires=t+timedelta(days=7))).id)
    high = save(db, Cost(host=host, dish=db.get(Recipe, recipes[0]).dish, ingredients=11200,
                         packaging=900, labour=1400, wastage=400, setup=0, expires=t+timedelta(days=7)))

    def launch(i, slot, status, *, pilot=False, cost=None, area="North Campus", price=12000, stock=12):
        item = save(db, Launch(recipe=recipes[i], slot=slots[slot], permission=permissions[i],
            cost=cost or costs[i], catchment=area, occasion=["Lunch", "Dinner"][slot],
            launch_kind="LEARNING_PILOT" if pilot else "COMMERCIAL", status=status,
            food=price, fee=2500, tax=0, stock=stock, budget=18000 if pilot else None, approved=pilot))
        if status != "RESEARCH":
            save(db, Interest(launch=item.id, student=students[1]))
        return item

    launch(0, 0, "OPEN")
    launch(0, 1, "DRAFT", pilot=True)
    launch(1, 0, "DRAFT", price=10000)
    launch(0, 1, "DRAFT", cost=high.id)
    launch(1, 1, "RESEARCH", price=9500)
    launch(0, 0, "RESEARCH", area="South Campus", price=13500)
    launch(1, 0, "RESEARCH", area="South Campus", price=10500)
