"""Held-out requests for the choice between one agent and a group. Each is (what is said, which group fits).

Written from the intent in words, without reading the rules that make the choice.
"""

ASKS = (
    # one
    ("hey whats all the stuff on my shoping list", "one"),
    ("can u compare my budget file with the elkjop reciept and tell me if the keybord cost more then what I put for fun", "one"),
    ("so whats the diffrence between an AI agent and a normal chatbot anyway", "one"),
    ("I keep hearing about Bird House and Paint Tool which one do you think sounds more fun", "one"),
    ("check when my math homework is due then put it in my calender the day before and tell me what day that is", "one"),
    ("can you chek all the short offers and say who can deliver the fastest", "one"),
    ("look through my downloads and find that report about wolfs", "one"),
    ("how many days are there left untill new years eve", "one"),
    ("write me like a two line message asking my freind if they wanna bike tomorow", "one"),
    ("quickly google who won the last football world cup", "one"),
    ("open my physics notes and add a line saying power is work divided by time", "one"),
    # helpers
    ("can you read all the long offers in documents and make me a ranking from cheapest to most expensiv", "helpers"),
    ("I need to know which of the long offers give atleast 5 years guarantee so go thru every one of them", "helpers"),
    ("theres a bunch of long offers in my Long folder whats the avrage price if you look at all of them", "helpers"),
    ("sum up each of the long offers for me in a couple lines, every single one in that folder", "helpers"),
    # research
    ("I want you to really dig into how much sleep teens need and use lots of diffrent sources", "research"),
    ("do a deep dive online on wether electric scooters are actualy better for the enviroment, compare what several studies say", "research"),
    ("research propperly how to keep a sourdough starter alive, read a bunch of sites and tell me where they disagree", "research"),
    # start_job
    ("yo can you add a dark mode to the Paint Tool code", "start_job"),
    ("the save button in Bird House does nothing can you get someone to fix that in the code", "start_job"),
    ("in Paint Tool make the eraser bigger and also fix undo while your in there", "start_job"),
    # split_work
    ("Bird House needs a high score list and Paint Tool needs a fill bucket, get both of those going", "split_work"),
    ("can you clean up the code in Paint Tool and meanwhile somone else writes a how to play guide for Bird House", "split_work"),
    ("I want a few agents at the same time, one looks up bird facts online one writes a poem about birds and one makes a packing list for camping", "split_work"),
)
