#!/usr/bin/python3

import json
import requests
import random
import platform
import sys
import os
import errno
import socket
import time
import configparser
import threading
from datetime import datetime
from requests import JSONDecodeError
import urllib3.exceptions
import shutil
import subprocess
from pathlib import Path

version = "v0.13.0"

def mkdir_p(newdir):
    Path(newdir).mkdir(parents=True, exist_ok=True)

if platform.system() == "Windows":
    # make color codes show up on windows properly, this library is not required on other operating systems
    from colorama import just_fix_windows_console
    import ctypes
    just_fix_windows_console()

    if os.getenv("APPDATA"):
        confpath = os.getenv("APPDATA") + "\\cstats\\"
    else:
        confpath = "cstats-config\\"

    def setwindowtitle(title):
        ctypes.windll.kernel32.SetConsoleTitleW("cstats " + version)

else:
    if os.getenv("XDG_CONFIG_HOME"):
        confpath = os.getenv("XDG_CONFIG_HOME") + "/cstats/"
    elif os.getenv("HOME"):
        confpath = os.getenv("HOME") + "/.config/cstats/"
    else:
        confpath = "./cstats-config/"

    def setwindowtitle(title):
        print("\033]0;" + title + "\007")

def cls():
    print("\033[H\033[2J\033[3J", end="")

# not using ccparser for colors everywhere for performance reasons
class colors:
    def __init__(self):
        # cstats color scheme colors
        self.reset = "\033[0m"
        if confvalues["general"]["eightColorMode"]:
            self.red = "\033[31m"
            self.aqua = "\033[36m"
            self.yellow = "\033[33m"
        else:
            self.red = "\033[91m"
            self.aqua = "\033[96m"
            self.yellow = "\033[93m"
        self.white = "\033[39m"

        # mc colors
        self.mc0 = "\033[30m"
        self.mc1 = "\033[34m"
        self.mc2 = "\033[32m"
        self.mc3 = "\033[36m"
        self.mc4 = "\033[31m"
        self.mc5 = "\033[35m"
        self.mc6 = "\033[33m"
        self.mc7 = "\033[37m"

        if confvalues["general"]["eightColorMode"]:
            self.mc8 = "\033[37m"
            self.mc9 = "\033[34m"
            self.mca = "\033[32m"
            self.mcb = "\033[36m"
            self.mcc = "\033[31m"
            self.mcd = "\033[35m"
            self.mce = "\033[33m"
        else:
            self.mc8 = "\033[90m"
            self.mc9 = "\033[94m"
            self.mca = "\033[92m"
            self.mcb = "\033[96m"
            self.mcc = "\033[91m"
            self.mcd = "\033[95m"
            self.mce = "\033[93m"
        self.mcf = "\033[97m"

        # &0 color code highlighted to be more visible on black background terminals (enableable on ccparser with config option)
        # not using background color to highlight because it needs to be reset somehow
        self.mc0highlight = self.mc8

def generatefilestructure():
    mkdir_p(confpath)
    mkdir_p(confpath + "capes/")
    cache = open(confpath + "uuidusernamecache", "a")
    cache.close()

# nested tuples, config section, name of config value, data type, default value
confvaluestodefine =  (
    ("general", "checkForUpdates", bool, True),
    ("general", "changeWindowTitle", bool, True),
    ("general", "enableLegacyTrackerAutoRefresh", bool, True),
    ("general", "enableChatAutoRefresh", bool, True),
    ("general", "highlightBlackColorCodes", bool, False),
    ("general", "defaultSubMenu", str, None),
    ("general", "showLocationMaps", bool, True),
    ("general", "showCharts", bool, True),
    ("general", "compactLists", bool, False),
    ("general", "dynamicListFormatFallback", bool, True),
    ("general", "displayColors", bool, True),
    ("general", "eightColorMode", bool, False),
    ("general", "nationlistTreeMode", bool, False),
    ("general", "showPlayersInNationTree", bool, False),
    ("general", "countryFlags", bool, False),
    ("general", "quickTopSearch", bool, False),

    ("editor", "cliConfigEditing", bool, False),
    ("editor", "guiEditor", str, None),
    ("editor", "cliEditor", str, None)
)

def generateconfig(section, name, datatype, value):
    conf = configparser.ConfigParser()
    conf.optionxform = str

    try:
        conf.read(confpath + "config.ini")
    except configparser.MissingSectionHeaderError:
        pass

    # check if section of config option to be created 
    try:
        conf[section]
    except KeyError:
        conf[section] = {}

    conf[section][name] = str(value)

    confini = open(confpath + "config.ini", "w")
    conf.write(confini)
    confini.close()

def generateallconfigs():
    for v in confvaluestodefine:
        section = v[0]
        name = v[1]
        datatype = v[2]
        value = v[3]

        generateconfig(section, name, datatype, value)

def readconfig(section, name, datatype, value):
    global confvalues

    # define dictionary if not already defined
    try:
        confvalues
    except NameError:
        confvalues = {}

    # define currently selected section as nested dictionary if not already defined (we love jank code)
    try:
        confvalues[section]
    except KeyError:
        confvalues[section] = {}

    conf = configparser.ConfigParser()
    conf.optionxform = str

    conf.read(confpath + "config.ini")

    try:
        if datatype is bool:
            confvalues[section][name] = conf.getboolean(section, name)
        elif datatype is int:
            confvalues[section][name] = conf.getint(section, name)
        elif datatype is float:
            confvalues[section][name] = conf.getfloat(section, name)
        elif datatype is str:
            # there is no function to explicitly get a string since the other functions automatically convert the string to other data types
            confvalues[section][name] = conf.get(section, name)
        else:
            raise ValueError("Invalid data type for config value " + name + " defined inside source code! This is not a configuration file issue.")
    except (configparser.NoOptionError, configparser.NoSectionError):
        generateconfig(section, name, datatype, value)
        readconfig(section, name, datatype, value)

def readallconfigs():
    for v in confvaluestodefine:
        section = v[0]
        name = v[1]
        datatype = v[2]
        value = v[3]

        readconfig(section, name, datatype, value)

def getapi(url, verify = True):
    request = requests.get(url, verify = verify)

    try:
        return json.loads(json.dumps(request.json())), request.status_code
    except JSONDecodeError:
        return True, request.status_code

def ccparser(s):
    # this is very jank feeling but it works i guess
    s = s.replace("&", "§")
    
    if confvalues["general"]["highlightBlackColorCodes"] == True:
        s = s.replace("§0", c.mc0highlight)
    else:
        s = s.replace("§0", c.mc0)

    s = s.replace("§1", c.mc1)
    s = s.replace("§2", c.mc2)
    s = s.replace("§3", c.mc3)
    s = s.replace("§4", c.mc4)
    s = s.replace("§5", c.mc5)
    s = s.replace("§6", c.mc6)
    s = s.replace("§7", c.mc7)
    s = s.replace("§8", c.mc8)
    s = s.replace("§9", c.mc9)
    s = s.replace("§a", c.mca)
    s = s.replace("§b", c.mcb)
    s = s.replace("§c", c.mcc)
    s = s.replace("§d", c.mcd)
    s = s.replace("§e", c.mce)
    s = s.replace("§f", c.mcf)

    s = s + c.reset
    return s

def unixtimetotime(unixtime):
    return datetime.fromtimestamp(unixtime).strftime("%Y-%m-%d %H:%M:%S")

def uuidtousername(uuid):
    mojangapiurl = "https://api.minecraftservices.com/minecraft/profile/lookup/" + uuid

    cache = open(confpath + "uuidusernamecache", "r+")
    content = cache.readlines()

    # this code is so janky and unreadable but it works somehow

    for i in content:
        # for each line in file, check if matching uuid is found, and if so return the line above (the username)
        if i == uuid + "\n":
            readline = content[content.index(i) - 1]
            return readline[:-1]
    else:
        # if the entire line is read through and nothing is found, add a new entry to the cache
        try:
            request, status = getapi(mojangapiurl)
            username = request["name"]
        except:
            # fall back to writing uuid instead of username in case of api issues (happens very often with mojang api, needs improvement)
            username = uuid

        cache.write(username + "\n" + uuid + "\n")

    cache.close()

    return username

def usernametouuid(username):
    mojangapiurl = "https://api.mojang.com/minecraft/profile/lookup/name/" + username

    request, status = getapi(mojangapiurl)
    
    uuid = request["id"]
    uuidwithdashes = uuid[:8] + "-" + uuid[8:12] + "-" + uuid[12:16] + "-" + uuid[16:20] + "-" + uuid[20:]

    return uuidwithdashes

def fixusernamecase(username):
    mojangapiurl = "https://api.mojang.com/minecraft/profile/lookup/name/" + username
    request, status = getapi(mojangapiurl)

    usernamefixed = request["name"]
    return usernamefixed

def updateCache():
    UUIDs = set([])
    with open(confpath + "uuidusernamecache", "r+") as cache:
        for line in cache.readlines():
            if len(line) == 37:
                UUIDs.add(line[:-1])
    with open(confpath + "uuidusernamecache", "w+") as cache:
        cache.write("")
    if len(UUIDs) == 0:
        print(c.yellow + "Cache empty, nothing to update." + c.reset)
        entertocontinue()
    else:
        for i, uuid in enumerate(UUIDs):
            columns = shutil.get_terminal_size().columns
            lines = shutil.get_terminal_size().lines
            upperSpace = (lines - 10) // 2
            leftSpace = (columns - 52) // 2
            updateScreen = f"""{'- UPDATING UUID USERNAME CACHE -':^52}
{c.yellow}{"This might take a few minutes.":^52}{c.reset}

{progressbar(int(((i+1)/len(UUIDs))*100))}

{' Total UUIDs:':>30} {len(UUIDs)}
{'Currently at:':>30} {i+1}

{progressindicator(i+1):^52}"""
            cls()
            print("\n"*(upperSpace-1))
            for line in updateScreen.split("\n"):
                print(" "*leftSpace + line)
            uuidtousername(uuid)
        entertocontinue()

def progressbar(percentage):
    base = "[" + f'{"="*(percentage//2):50}' + "]"
    barList = list(base)
    for l in range(len(str(percentage))+1):
        barList.pop(len(barList)//2)
    barList[(len(barList)//2)] = str(percentage) + "%"
    result = ""
    for char in barList:
        result += char
    return result

def progressindicator(index):
    animation = []
    for i in range(10):
        animation.append("."*(9-i) + "\\" + "."*(i*2) + "/" + "."*(9-i))
    for i in range(10):
        animation.append("."*i + "/" + "."*(18-i*2) + "\\" + "."*i)
    while index > 20:
        index -= 20
    return animation[index-1]

def apiTestMode():
    apis = (
        ("https://api.retromc.org/api/v1/server/players",
         "https://api.retromc.org/api/v1/server/chat",
         #"https://api.retromc.org/api/v1/server/tps",
         "https://api.retromc.org/api/v1/village/getVillageList",
         "https://api.retromc.org/api/v1/village/getVillage?uuid=6fa0551d-241a-4a70-a470-2a4ab14e5524",
         "https://api.retromc.org/api/v1/nation/getNationList",
         "https://api.retromc.org/api/v1/nation/getNation?uuid=e43c5f08-c815-40de-990f-449f8021a4c9",
         #"https://api.retromc.org/api/v1/shop/getShops",
         "https://api.retromc.org/api/v1/statistics/player?uuid=c4de7343-9b36-436a-9db3-ea34535dcb3a",
         "https://api.retromc.org/api/v1/statistics/leaderboard?key=blocksPlaced"),
        ("https://statistics.retromc.org/api/nations",
         "https://statistics.retromc.org/api/countries",
         "https://statistics.retromc.org/api/shops",
         "https://statistics.retromc.org/api/trades",
         "https://statistics.retromc.org/api/online?username=Pilzhut5",
         "https://statistics.retromc.org/api/user_villages?uuid=c4de7343-9b36-436a-9db3-ea34535dcb3a",
         "https://statistics.retromc.org/api/bans?uuid=2cfc6452-a6b4-4c49-982e-492eaa3a14ec"),
        ("https://servers.legacyminecraft.com/api/getStats",
         "https://servers.legacyminecraft.com/api/getGlobalHistory",
         "https://servers.legacyminecraft.com/api/getPlayersOnline?id=10",
         "https://servers.legacyminecraft.com/api/getPlayer?player=Pilzhut5",
         "https://servers.legacyminecraft.com/api/getServerJoins?player=Pilzhut5&id=10",
         "https://servers.legacyminecraft.com/api/getServerHistory?id=10"),
        ("https://dashboard.retromc.org/api/me",)
        )
    print(c.aqua + "CSTATS" + c.reset + " API TEST MODE  " + c.mcb + "=====" + c.mc3 + "=====" + c.mc7 + "=====" + c.mc8 + "=====" + c.reset + "\n")
    print("OFFICIAL RETROMC APIS")
    for api in apis[0]:
        try:
            request, status = getapi(api)
            print(api + "\t" + str(status) + "\t", end="")
            if request["error"] == False:
                print(c.aqua + "Success" + c.reset)
            else:
                print(c.red + "Failed" + c.reset)
        except:
            print(c.red + "FAILED" + c.reset)
    print("\nUNOFFICIAL RETROMC APIS")
    for api in apis[1]:
        try:
            request, status = getapi(api)
            print(api + "\t" + str(status) + "\t", end="")
            if api != apis[1][-1]:
                if request["status"] == True:
                    print(c.aqua + "Success" + c.reset)
                else:
                    print(c.red + "Failed" + c.reset)
            else:
                if request["bans"][14]["id"] == "0b991":
                    print(c.aqua + "Success" + c.reset)
                else:
                    print(c.red + "Failed" + c.reset)
        except Exception as e:
            print(c.red + "FAILED" + c.reset)
            print(e)
    print("\nLEGACYTRACKER APIS")
    for api in apis[2]:
        try:
            request, status = getapi(api)
            print(api + "\t" + str(status) + "\t", end="")
            if request["success"] == True:
                print(c.aqua + "Success" + c.reset)
            else:
                print(c.red + "Failed" + c.reset)
        except:
            print(c.red + "FAILED" + c.reset)
    print("\nSECRET RETROMC DASHBOARD API") # way overselling it for what it is
    for api in apis[3]:
        try:
            request, status = getapi(api)
            print(api + "\t" + str(status) + "\t", end="")
            if request["signedIn"] == False:
                print(c.aqua + "Success" + c.reset)
            else:
                print(c.aqua + "Success" + c.reset)
        except:
            print(c.red + "FAILED" + c.reset)
    print()
    entertocontinue()

def entertocontinue(message = None):
    # checking inside the function as jank fix to displayColors not applying to c.aqua declared within the function
    if message == None:
        message = "\nPress " + c.aqua + "ENTER" + c.reset + " to return to previous menu.\n"

    input(message)

def removeweirda(strold):
    # remove Â from display names because the api puts them there for no reason
    strnew = strold.replace("Â", "")
    return strnew

def displayworldmap(x, y, z):
    print("\n\nView on Overviewer:\nhttps://world.retromc.org/overviewer/#/" + str(x)  + "/64/" + str(z) +"/-3/")
    # y level is incremented by 2 to make the player not spawn in the floor
    print("\nView on Bluemap:\nhttps://world.retromc.org/bluemap/#overworld:" + str(x) + ":" + str(y + 2) + ":" + str(z) + ":0:0:0:0:0:free")

def printifexistsinlist(requestlist, item, fallback = "0"):
    # jank function to fix rmc playerstats randomly not populating fields with data if the value is 0
    if item in requestlist:
        return requestlist[item]
    else: 
        return fallback

def commaloop(value, separator = ", "):
    if value != 0:
        print(separator, end = "")

def camelCaseToNormal(TheString):
    output = ""
    for char in TheString:
        if char.isupper():
            output += " " + char.lower()
        else:
            output += char
    return output

def getCountryFlag(code):
    indicatorList = []
    for char in code:
        indicatorList.append(chr(127397+ord(char)))
    return "".join(indicatorList)

def getTerminalWidth():
    if platform.system() == "Windows":
        return shutil.get_terminal_size().columns - 1
    else:
        return shutil.get_terminal_size().columns

def randomquote():
    splashes = [
        "\"GUI soon(tm)\" - samcraft3",
        "\"fer\" - Krissofer",
        "\"chatGPT-free code!\" - samcraft3",
        "\";3\" - ospence5",
        "\"Up to 4 times more Notchcode\" - Krissofer",
        "\"Now with more Notchcode(tm)\" - SvGaming234",
        "\"Maybe RetroMC is the friends we met along the way?\" - Pittofer",
        "\"Jthings are Just better\" - Pittofer",
        "\"guh\" - SvGaming234",
        "\"Coming soon(TM) to theaters and computers near you!\" - Noggisoggi",
        "\"Together, we are RetroMC!\" - Noggisoggi",
        "\"true and real\" - Orknarok_666, Noggisoggi, CruxyMC, among others",
        "\"wb\" - Many players",
        "\"fer fer\" - Many people; mainly Pittofer, Krissofer & SvGaming",
        "\"hmmmm\" - Noggisoggi & many people",
        "\"https://wiki.retromc.org/\" - Noggisoggi & RetroMC staff",
        "\"Now with less Notchcode(TM)\" - Noggisoggi",
        "\"holy\" - Orknarok_666, CruxyMC, Noggisoggi and several others",
        "\"h\" - Ade1ie",
        "\"how dee feller\" - Many people, adapted from Orknarok_666",
        "\".;,;.\" - Grassboii",
        "\"/vote day\" - Many players",
        "\"Brown bricks in Minecrap\" - Many people, adapted from an Inspector Gadget parody made by Mike Matei",
        "\"All hail Scout (not the TF2 one)\" - Noggisoggi",
        "\"Crystallitis and plasmoids? In *my* RetroMC? It's more likely than you think.\" - Noggisoggi",
        "\"Authenticated with uhhhhhh Nodes.\" - Noggisoggi",
        "\"oh god Scout's staring into my soul pleas send help us help you help us all\" - Noggisoggi",
        "\"instructions unclear; found red crystals on the back of head\" - Noggisoggi",
        "\"A certain VC is known to be one of the epicenters of brane rot..\" - Noggisoggi",
        "\"wb\" - Literally everyone on the server",
        "\"/home supersecretduplicationstashferfer\" - SvGaming234",
        "\"ÂÂÂÂÂÂÂÂÂÂÂÂ\" - The RMC player list API for no reason",
        "\"h\" - Ade1ie",
        "\"its ferfer not fer fer\" - SvGaming234",
        "\"the retromc\" - Noggisoggi",
        "\"You cannot afford to kill a Wild_Wolf\" - zavdav",
        "\"Is it C-stats, Cstats, or c-stats, cstats? That is the question.\" - Ade1ie",
        "\"its cstats ferfer\" - SvGaming234",
        "\"MOAR SPLASHES\" - zavdav",
        "\"ChestShopHistory\" - zavdav",
        "\"plugin.getFundamentalsLanguageConfig.getMessage(\"player_not_found_full\");\" - zavdav",
        "\"Is 42 the meaning of life?\" - Jaoheah",
        "\"Jaoheah was here on 10/31/2024 at 10:31 PM ET\" - Jaoheah",
        "\"blue and teal\" - Grassboii",
        "\"glue and seal\" - Grassboii",
        "\"double it and give it to the next person\" - Grassboii",
        "\"so real\" - Grassboii",
        "\"zuh?\" - Grassboii",
        "\"guh?\" - Grassboii",
        "\"free cake!\" - Grassboii",
        "\"/!\\ /!\\\" - Grassboii",
        "\"/kit food\" - Grassboii",
        "\"guys look, it's josh!\" - Grassboii",
        "\"test toast\" - Grassboii",
        "\"guhuhuhuh\" - Grassboii",
        "\"har har har har har har har har har har. har har har har, har har har har...\" - Grassboii",
        "\"plasmoid sighted\" - Grassboii",
        "\"boy dinner recipe: one (1) hot pocket, fifteen (15) doritos\" - Golden_MC",
        "\"svgaming234.github.io/cactus\" - SvGaming234",
        "\"ok\" - ScaryAdmin",
        "\"admin\" - bb771",
        "\"anyone wanna place a hit on someone\" - bb771",
        "\"isle\" - tronitas46",
        "\"No encontrado ;)\" - The RetroMC API",
        "\"boss makes a dollar, I make a dime. This is why I play rmc on company time\" - 0pyr",
        "\"wtf is audioprocessingobject\" - SvGaming234",
        "\"wdym other updates are in progress\" - SvGaming234",
        "\"just try catch every single thing in playerstats at this point\" - Pilzhut5"
    ]

    print(c.yellow + splashes[random.randint(0, len(splashes) - 1)] + c.reset)

class RetroMC:
    @staticmethod
    def playerlist():
        request, status = getapi("https://api.retromc.org/api/v1/server/players")

        print("There are " + c.aqua + str(request["player_count"]) + c.reset + " out of a maximum " + c.aqua + str(request["max_players"]) + c.reset + " players online.\n\nOutput format:")
        print("Rank and display name | Username | Player UUID | X coord | Y coord | Z coord\n")

        for i in range(0, request["player_count"]):
            # remove Â from display names because the api puts them there for no reason
            displayname = removeweirda(request["players"][i]["display_name"])

            if request["players"][i]["x"] == 0 and request["players"][i]["y"] == 0 and request["players"][i]["z"] == 0:
                listfmt = "{display} | {user} | {uuid} | Coordinates: Unknown, player's coordinates are hidden"

                print(listfmt.format(
                    display = ccparser(displayname),
                    user = request["players"][i]["name"], 
                    uuid = request["players"][i]["uuid"]
                ))
            else:
                listfmt = "{display} | {user} | {uuid} | X:{xcoord}, Y:{ycoord}, Z:{zcoord}"

                print(listfmt.format(
                    display = ccparser(displayname),
                    user = request["players"][i]["name"], 
                    uuid = request["players"][i]["uuid"], 
                    xcoord = str(round(request["players"][i]["x"], 1)),
                    ycoord = str(round(request["players"][i]["y"], 1)),
                    zcoord = str(round(request["players"][i]["z"], 1))
                ))

        entertocontinue()
        rmc.menu()

    @staticmethod
    def chatthread(stopevent):
        printedMessages = []
        print("Displaying recently sent messages. (does " + c.aqua + "NOT" + c.reset + " display Discord messages)\n")
        if confvalues["general"]["enableChatAutoRefresh"]:
            print("Press " + c.aqua + "ENTER" + c.reset + " to return to the RetroMC menu.\n")
        while True:
            request, status = getapi("https://api.retromc.org/api/v1/server/chat")

            if stopevent.is_set():
                break

            for i in range(0, len(request["messages"])):
                if request["messages"][i] not in printedMessages:
                    printedMessages.append(request["messages"][i])
                    listfmt = "{display}: {message}"
                    # remove Â from display names because the api puts them there for no reason
                    displayname = removeweirda(request["messages"][i]["display_name"])

                    if request["messages"][i]["channel"] == "global":
                        print(listfmt.format(
                            display = ccparser(displayname),
                            message = ccparser(request["messages"][i]["message"])
                        ))
                    # system seems to be used for join/leave messages
                    elif request["messages"][i]["channel"] == "system":
                        print(ccparser(request["messages"][i]["message"]))
                    # didnt see any other types while testing, this should make it clear if there is anything else
                    else:
                        print(c.red + "[UNKNOWN MESSAGE TYPE] " + c.reset + ccparser(request["messages"][i]["message"]))

            if stopevent.is_set():
                break
            # This is for cleaning up the list to prevent the RAM from filling over time
            for msg in request["messages"]:
                if msg not in printedMessages:
                    printedMessages.pop(0)

            if confvalues["general"]["enableChatAutoRefresh"]:
                time.sleep(2)
                if stopevent.is_set():
                    break
            else:
                print("\nPress " + c.aqua + "ENTER" + c.reset + " to return to the RetroMC menu.")
                break

    @staticmethod
    def chat():
        stopevent = threading.Event()
        initthread = threading.Thread(target=rmc.chatthread, args=(stopevent,))
        initthread.start()
        #initthread.join()

        input()
        stopevent.set()
        rmc.menu()

    @staticmethod
    def villagelist():
        request, status = getapi("https://api.retromc.org/api/v1/village/getVillageList")
        totalcount = len(request["villages"])
        search = ""
        villagesToPrint = {
            "name": [],
            "owner": [],
            "uuid": []
            }
        if confvalues["general"]["quickTopSearch"]:
            search = input("Quick village search: ")
            if search in ("0", "exit"):
                rmc.menu()
            print("\nDisplaying search results of RetroMC villages.\n")
        else:
            print("Displaying list of " + c.aqua + "all" + c.reset + " RetroMC villages.\n")
            searchIndex = {
                "names": [],
                "ownerName": [],
                "ownerUuid": [],
                "uuid": []
                }
        for i in range(totalcount):
            if search in request["villages"][i]["name"] or search in request["villages"][i]["owner"] or search in request["villages"][i]["uuid"]:
                for value in ("name", "owner", "uuid"):
                    villagesToPrint[value].append(request["villages"][i][value])
        print("Total village count: " + str(totalcount) + "\n")
        nameColonWidth = 0
        for i in range(totalcount):
            nameLength = len(request["villages"][i]["name"])
            if nameLength > nameColonWidth:
                nameColonWidth = nameLength
        overallWidth = nameColonWidth + 78
        if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
            print("\nOutput format:\nVillage name | Village owner | Village UUID\n")
            for i in range(totalcount):
                print(f'{villagesToPrint["name"][i]} | {uuidtousername(villagesToPrint["owner"][i])} | {villagesToPrint["uuid"][i]}')
                if confvalues["general"]["quickTopSearch"] == False:
                    searchIndex["names"].append(request["villages"][i]["name"])
                    searchIndex["ownerName"].append(uuidtousername(request["villages"][i]["owner"]))
                    searchIndex["ownerUuid"].append(request["villages"][i]["owner"])
                    searchIndex["uuid"].append(request["villages"][i]["uuid"])
        else:
            listfmt = "{name:{nameColWidth}} | {owner:36} | {villageuuid}"

            print(f"{'VILLAGE NAME':^{nameColonWidth}} | {'VILLAGE OWNER':^36} | {'VILLAGE UUID':^36}")

            for i in range(len(villagesToPrint["name"])):
                if confvalues["general"]["quickTopSearch"] == False:
                    searchIndex["names"].append(request["villages"][i]["name"])
                    searchIndex["ownerName"].append(uuidtousername(request["villages"][i]["owner"]))
                    searchIndex["ownerUuid"].append(request["villages"][i]["owner"])
                    searchIndex["uuid"].append(request["villages"][i]["uuid"])
                print(listfmt.format(
                    name = villagesToPrint["name"][i],
                    owner = uuidtousername(villagesToPrint["owner"][i]),
                    villageuuid = villagesToPrint["uuid"][i],
                    nameColWidth = nameColonWidth
                ))

        print("\nTotal village count: " + str(totalcount))

        if confvalues["general"]["quickTopSearch"]:
            entertocontinue()
        else:
            answer = None
            while answer != "":
                answer = input("\nPress " + c.aqua + "ENTER" + c.reset + " to return to the previous menu, or type to search: ")
                if answer != "":
                    print("\nSearch results:\n")
                    itemsToPrint = set() # a bit jank syntax, but works, only alternative I see would be: iTP={0}; iTP.clear()
                    for key in searchIndex.keys():
                        for index, element in enumerate(searchIndex[key]):
                            if answer in element:
                                itemsToPrint.add(index)
                    if len(itemsToPrint) < 1:
                        print("No search results")
                    else:
                        if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
                            print("\nOutput format:\nVillage name | Village owner | Village UUID\n")
                            listfmt = "{name} | {owner} | {villageuuid}"
                        else:
                            print(f"{'VILLAGE NAME':^{nameColonWidth}} | {'VILLAGE OWNER':^36} | {'VILLAGE UUID':^36}")
                            listfmt = "{name:{nameColWidth}} | {owner:36} | {villageuuid}"
                        for index in itemsToPrint:
                            print(listfmt.format(
                                name = searchIndex["names"][index],
                                owner = searchIndex["ownerName"][index],
                                villageuuid = searchIndex["uuid"][index],
                                nameColWidth = nameColonWidth
                                ))
        rmc.menu()

    @staticmethod
    def villagedetails():
        print("Enter the " + c.aqua + "village name" + c.reset + ":")
        village = input("> ").lower()

        if village == "exit" or village == "0":
            rmc.menu()

        request, status = getapi("https://api.retromc.org/api/v1/village/getVillageList")

        print("\nDisplaying " + c.aqua + "village details" + c.reset + ".\n")

        for i in range(0, len(request["villages"])): 
            if request["villages"][i]["name"].lower() == village:
                villageuuid = request["villages"][i]["uuid"]
                break
        else:
            cls()
            print(c.red + "Error: Village not found." + c.reset)
            rmc.villagedetails()

        request2, status2 = getapi("https://api.retromc.org/api/v1/village/getVillage?uuid=" + villageuuid)
        
        print("Name: " + str(request2["name"]))
        print("Village UUID: " + str(request2["uuid"]))
        print("Owner: " + uuidtousername(request2["owner"]))
        print("Location: X:" + str(request2["spawn"]["x"]) + ", Y:" + str(request2["spawn"]["y"]) + ", Z:" + str(request2["spawn"]["z"]) + " in world " + request2["spawn"]["world"])

        if confvalues["general"]["showLocationMaps"] == True:
            rmc.locationMap(str(request2["name"]), request2["spawn"]["x"], request2["spawn"]["y"], request2["spawn"]["z"], request2["spawn"]["world"])
            print()
        if request2["creationTime"] != 1640995200:
            print("Creation time: " + unixtimetotime(request2["creationTime"]))
        else:
            print("Creation time: Unknown (likely lost in Towny > JVillage transfer)")
            
        print("Balance: " + str(round(request2["balance"], 2)))
        print("Claim count: " + str(request2["claims"]))
        print("Assistants: " + str(len(request2["assistants"])))
        print("Members: " + str(len(request2["members"])))

        print("\nVillage flags: ")

        for flag in request2["flags"]:
            print(flag + ": " + str(request2["flags"][flag]))

        print("\nActivity:\n")

        rmc.printPayouts(request2["name"], request2["activity"], request2["payments"], nation=False)

        print("\nAssistants:")
        if len(request2["assistants"]) > 0:    
            for i in range(0, len(request2["assistants"])):
                commaloop(i)
                print(uuidtousername(request2["assistants"][i]), end="")
        else:
            print("No assistants :(", end="")

        print("\n\nMembers:")
        if len(request2["members"]) > 0:
            for i in range(0, len(request2["members"])):
                commaloop(i)
                print(uuidtousername(request2["members"][i]), end="")
        else:
            print("No members :(", end="")

        displayworldmap(request2["spawn"]["x"], request2["spawn"]["y"], request2["spawn"]["z"])

        print("\nView on J-Stats:\nhttps://statistics.retromc.org/village/" + str(request2["uuid"]))

        entertocontinue()
        rmc.menu()

    @staticmethod
    def nationlist():
        request, status = getapi("https://api.retromc.org/api/v1/nation/getNationList")
        totalcount = len(request["nations"])
        if confvalues["general"]["nationlistTreeMode"]:
            print("Displaying tree of " + c.aqua + "all" + c.reset + " RetroMC nations.\n\n.")
            for nation in request["nations"]:
                request2, status2 = getapi("https://api.retromc.org/api/v1/nation/getNation?uuid=" + nation["uuid"])
                if nation == request["nations"][-1:][0]:
                    print("\u2514\u2500\u2500 "+nation["name"])
                    f = " "
                else:
                    print("\u251c\u2500\u2500 "+nation["name"])
                    f = "\u2502"
                if nation["villages"] > 0:
                    for village in request2["villages"]:
                        if village == request2["villages"][-1:][0]:
                            print(f"{f}   \u2514\u2500\u2500 "+village["name"])
                            fi = " "
                        else:
                            print(f"{f}   \u251c\u2500\u2500 "+village["name"])
                            fi = "\u2502"
                        if confvalues["general"]["showPlayersInNationTree"]:
                            request3, status3 = getapi("https://api.retromc.org/api/v1/village/getVillage?uuid=" + village["uuid"])
                            owner = request3["owner"]
                            assistants = []
                            members = []
                            for assistant in request3["assistants"]:
                                if assistant != owner:
                                    assistants.append(assistant)
                            for member in request3["members"]:
                                if member not in assistants and member != owner:
                                    members.append(member)
                            if len(assistants) == 0 and len(members) == 0:
                                print(f"{f}   {fi}   \u2514\u2500\u2500 " + uuidtousername(owner))
                            else:
                                print(f"{f}   {fi}   \u251c\u2500\u2500 " + uuidtousername(owner))
                            for assistant in assistants:
                                if assistant == assistants[-1:][0] and len(members) == 0:
                                    print(f"{f}   {fi}   \u2514\u2500\u2500 " + uuidtousername(assistant))
                                else:
                                    print(f"{f}   {fi}   \u251c\u2500\u2500 " + uuidtousername(assistant))
                            for member in members:
                                if member == members[-1:][0]:
                                    print(f"{f}   {fi}   \u2514\u2500\u2500 " + uuidtousername(member))
                                else:
                                    print(f"{f}   {fi}   \u251c\u2500\u2500 " + uuidtousername(member))
        else:
            print("Displaying list of " + c.aqua + "all" + c.reset + " RetroMC nations.\n")
            nameColonWidth = 11
            villageCountWidth = 14
            for nation in request["nations"]:
                if len(nation["name"]) > nameColonWidth:
                    nameColonWidth = len(nation["name"])
                if len(str(nation["villages"])) > villageCountWidth:
                    villageCountWidth = len(str(nation["villages"]))
            overallWidth = nameColonWidth + villageCountWidth + 81
            if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
                print("\nOutput format: Nation name | Nation owner | Total villages | Nation UUID\n")
                for i in range(totalcount):
                    print(f'{request["nations"][i]["name"]} | {uuidtousername(request["nations"][i]["owner"])} | {request["nations"][i]["villages"]} | {request["nations"][i]["uuid"]}')
            else:
                listfmt = "{name:{nameColonWidth}} | {owner:36} | {villages:{villageCountWidth}} | {nationuuid}"

                print(f'{"NATION NAME":^{nameColonWidth}} | {"NATION OWNER":^36} | {"TOTAL VILLAGES":^{villageCountWidth}} | {"NATION UUID":^36}')

                for i in range(0, totalcount):
                    print(listfmt.format(
                        name = request["nations"][i]["name"],
                        owner = uuidtousername(request["nations"][i]["owner"]),
                        villages = request["nations"][i]["villages"],
                        nationuuid = request["nations"][i]["uuid"],
                        nameColonWidth = nameColonWidth,
                        villageCountWidth = villageCountWidth
                    ))

        print("\nTotal nation count: " + str(totalcount))

        entertocontinue()
        rmc.menu()

    @staticmethod
    def nationdetails():
        print("Enter the " + c.aqua + "nation name" + c.reset + ":")
        nation = input("> ").lower()

        if nation == "exit" or nation == "0":
            rmc.menu()

        request, status = getapi("https://api.retromc.org/api/v1/nation/getNationList")

        print("\nDisplaying " + c.aqua + "nation details" + c.reset + ".\n")

        for i in range(0, len(request["nations"])): 
            if request["nations"][i]["name"].lower() == nation:
                nationuuid = request["nations"][i]["uuid"]
                break
        else:
            cls()
            print(c.red + "Error: Nation not found." + c.reset)
            rmc.nationdetails()

        request2, status2 = getapi("https://api.retromc.org/api/v1/nation/getNation?uuid=" + nationuuid)
        
        print("Name: " + str(request2["name"]))
        print("Nation UUID: " + str(request2["uuid"]))
        print("Owner: " + uuidtousername(request2["owner"]))
        print("Creation time: " + unixtimetotime(request2["creationTime"]))   
        print("Balance: " + str(round(request2["balance"], 2)))
        print("Total member villages: " + str(len(request2["villages"])))

        print("\nVillages:\n")

        if len(request2["villages"]) > 0:
            # sort villages in nation by top activity, bit jank but works
            sortedvillages = sorted(request2["villages"], key=lambda sortedvillages: sortedvillages["activityCurrentWeek"], reverse=True)
            maxNameLength = 4
            maxActivityLength = 8
            if len(str(round(sortedvillages[0]["activityCurrentWeek"], 2))) > 8:
                maxActivityLength = len(str(round(sortedvillages[0]["activityCurrentWeek"], 2)))
            else:
                maxActivityLength = 8
            for village in range(len(sortedvillages)):
                if len(sortedvillages[village]["name"]) > maxNameLength:
                    maxNameLength = len(sortedvillages[village]["name"])
            overallWidth = maxNameLength + maxActivityLength + 42
            if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
                print("\nOutput format: \nVillage name | Activity score this week (sorted by it) | Village UUID\n")
                listfmt = "{villagename} | {activitythisweek} | {villageuuid}"
            else:
                print(f'{"NAME":^{maxNameLength}} | {"ACTIVITY":^{maxActivityLength}} | {"VILLAGE UUID":^36}')
                listfmt = "{villagename:{maxNameLength}} | {activitythisweek:{maxActivityLength}} | {villageuuid}"
            for i in range(0, len(sortedvillages)):
                print(listfmt.format(
                    villagename = sortedvillages[i]["name"],
                    activitythisweek = str(round(sortedvillages[i]["activityCurrentWeek"], 2)),
                    villageuuid = sortedvillages[i]["uuid"],
                    maxNameLength = maxNameLength,
                    maxActivityLength = maxActivityLength
                ))
        else:
            print("No villages found :(", end="")
            
        print("\nActivity:\n")

        rmc.printPayouts(request2["name"], request2["activity"], request2["payments"], nation=True)

        print("\nView on J-Stats:\nhttps://statistics.retromc.org/nation/" + str(request2["uuid"]))

        entertocontinue()
        rmc.menu()

    @staticmethod
    def printPayouts(name, activity, payments, nation=False):
        if nation:
            activityObject = "nation"
        else:
            activityObject = "village"
        print("Current activity week: " + activity["currentWeek"])
        print("Total activity score this week: " + str(round(activity["currentWeekScore"], 2)))

        print("\nHistorical activity and payouts:\n\n")

        # >1 because current week counts, while having no payment data
        if len(activity["weeks"]) > 1:
            sortedweeks = sorted(activity["weeks"], reverse=True)

            maxScoreLength = 8
            maxPayoutLength = 6
            for week in sortedweeks:
                weekscore = str(round(activity["weeks"][week], 2)) if week in sortedweeks else " -- "
                weekpayout = str(round(payments["weeks"][week], 2)) if week in payments["weeks"] else " --"
                if len(weekscore) > maxScoreLength:
                    maxScoreLength = len(weekscore)
                if len(weekpayout) > maxPayoutLength:
                    maxPayoutLength = len(weekpayout)
            overallWidth = maxScoreLength+maxPayoutLength+15

            if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
                print("Output format:\nActivity week | Activity score | Activity payout\n")
                listfmt = "{week} | {score} | ${payout}"
            else:
                print(f'{"WEEK":^8} | {"ACTIVITY":^{maxScoreLength}} | {"PAYOUT":^{maxPayoutLength}}')
                listfmt = "{week:8} | {score:{maxScoreLength}} | ${payout:{maxPayoutLength}}"

            weekstoshowlen = len(sortedweeks)
            # limit shown size to 10 weeks for now (counting starts at 1 for the iteration)
            if weekstoshowlen > 11:
                weekstoshowlen = 11

            for i, week in enumerate(sortedweeks):
                print(listfmt.format(
                    week = sortedweeks[i],
                    score = str(round(activity["weeks"][sortedweeks[i]], 2)) if week in sortedweeks else " -- ",
                    payout = str(round(payments["weeks"][sortedweeks[i]], 2)) if week in payments["weeks"] else " --",
                    maxScoreLength = maxScoreLength,
                    maxPayoutLength = maxPayoutLength
                    ))
            if confvalues["general"]["showCharts"] == True:
                print("\nPayout chart:")
                rmc.showActivityPayoutChart(name, activity["weeks"], payments["weeks"], sortedweeks)
        else:
            print("None yet...")

        print(f"\nTotal lifetime {activityObject} score: " + str(round(activity["lifetime"], 2)))
        print(f"Total lifetime {activityObject} payout: $" + str(round(payments["lifetime"], 2)))

    @staticmethod
    def trades():
        print("Displaying " + c.aqua + "recent" + c.reset + " RetroMC trades.\n")
        request, status = getapi("https://statistics.retromc.org/api/trades")
        if request["mode"] != "groups":
            print(c.red + "Unknown mode!" + c.reset)
        widths = {
            "customer": 8,
            "itemLabel": 4,
            "boughtUnits": 6,
            "soldUnits": 4,
            "owner": 5,
            "net": 3
            }
        for row in request["rows"]:
            for stat in ("customer", "itemLabel", "boughtUnits", "soldUnits"):
                if len(str(row[stat])) > widths[stat]:
                    widths[stat] = len(str(row[stat]))
            netwidth = len(("$"+str(round(row["soldMoney"]-row["boughtMoney"], 2))).replace("$-", "-$"))
            if netwidth > widths["net"]:
                widths["net"] = netwidth
            ownerwidth = len(f'{row["owner"]} ({row["signs"][0]["x"]}, {row["signs"][0]["y"]}, {row["signs"][0]["z"]} @ {row["signs"][0]["world"]})')
            if ownerwidth > widths["owner"]:
                widths["owner"] = ownerwidth
        overallWidth = len(str(unixtimetotime(request["rows"][0]["newestAt"]))) + 21
        for w in widths.values():
            overallWidth += w
        if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
            print("\nOutput format:\nDate & Time | Customer | Item | Bought | Sold | Net | Shop\n")
            for row in request["rows"]:
                print(f'{unixtimetotime(row["oldestAt"])} | {row["customer"]} | {row["itemLabel"]} | {row["boughtUnits"]} | {row["soldUnits"]} | {("$"+str(round(row["soldMoney"]-row["boughtMoney"], 2))).replace("$-", "-$")} | {row["owner"]} ({row["signs"][0]["x"]}, {row["signs"][0]["y"]}, {row["signs"][0]["z"]} @ {row["signs"][0]["world"]})')
        else:
            print(f'{"DATE & TIME":^{len(str(unixtimetotime(request["rows"][0]["newestAt"])))}} | {"CUSTOMER":^{widths["customer"]}} | {"ITEM":^{widths["itemLabel"]}} | {"BOUGHT":^{widths["boughtUnits"]}} | {"SOLD":^{widths["soldUnits"]}} | {"NET":^{widths["net"]}} | {"OWNER":^{widths["owner"]}}')
            for row in request["rows"]:
                print(f'{unixtimetotime(row["oldestAt"]):{len(str(unixtimetotime(request["rows"][0]["newestAt"])))}} | {row["customer"]:{widths["customer"]}} | {row["itemLabel"]:{widths["itemLabel"]}} | {row["boughtUnits"]:{widths["boughtUnits"]}} | {row["soldUnits"]:{widths["soldUnits"]}} | {("$"+str(round(row["soldMoney"]-row["boughtMoney"], 2))).replace("$-", "-$"):{widths["net"]}} | {row["owner"]} ({row["signs"][0]["x"]}, {row["signs"][0]["y"]}, {row["signs"][0]["z"]} @ {row["signs"][0]["world"]})')

        entertocontinue()
        rmc.menu()

    @staticmethod
    def countries():
        request, status = getapi("https://statistics.retromc.org/api/countries")
        countryCount = len(request["data"])

        print("Displaying a list of " + c.aqua + "all" + c.reset + " countries.\n")
        widths = {
            "country": 7,
            "players": 7,
            "activePlayers": 6,
            "playTime": 8,
            "metersTraveled": 8,
            "economy": 7,
            "activeEconomy": 14,
            "blocksPlaced": 6,
            "blocksDestroyed": 6,
            "creaturesKilled": 4,
            "playersKilled": 5,
            "playerDeaths": 6
            }

        for country in request["data"]:
            for stat in country:
                if isinstance(country[stat], str):
                    w = len(country[stat])
                else:
                    if country[stat] == round(country[stat]):
                        w = len(str(country[stat]))
                    else:
                        w = len(f"{country[stat]:.2f}")
                if widths[stat] < w:
                    widths[stat] = w
        overallWidth = sum(widths.values()) + len(str(countryCount)) + len(widths)*3
        if confvalues["general"]["compactLists"] or confvalues["general"]["dynamicListFormatFallback"] and overallWidth > getTerminalWidth():
            print("\nOutput format:\n# | Country | Players | Active | Playtime | Distance | Economy | Active Economy | Placed | Broken | Mobs | Kills | Deaths\n")
            for i in range(countryCount):
                print(i+1, end="")
                for stat in ("country", "players", "activePlayers", "playTime", "metersTraveled", "economy", "activeEconomy", "blocksPlaced", "blocksDestroyed", "creaturesKilled", "playersKilled", "playerDeaths"):
                    if stat == "country" and confvalues["general"]["countryFlags"]:
                        print(" | " + getCountryFlag(request["data"][i][stat]) + request["data"][i][stat], end="")
                    else:
                        print(" | " + str(request["data"][i][stat]), end="")
                print()
        else:
            print(f'{"#":^{len(str(countryCount))}} | {"COUNTRY":^{widths["country"]}} | {"PLAYERS":^{widths["players"]}} | {"ACTIVE":^{widths["activePlayers"]}} | {"PLAYTIME":^{widths["playTime"]}} | {"DISTANCE":^{widths["metersTraveled"]}} | {"ECONOMY":^{widths["economy"]}} | {"ACTIVE ECONOMY":^{widths["activeEconomy"]}} | {"PLACED":^{widths["blocksPlaced"]}} | {"BROKEN":^{widths["blocksDestroyed"]}} | {"MOBS":^{widths["creaturesKilled"]}} | {"KILLS":^{widths["playersKilled"]}} | {"DEATHS":^{widths["playerDeaths"]}}')
            for i in range(countryCount):
                print(f"{i+1:{len(str(countryCount))}}", end="")
                for stat in ("country", "players", "activePlayers", "playTime", "metersTraveled", "economy", "activeEconomy", "blocksPlaced", "blocksDestroyed", "creaturesKilled", "playersKilled", "playerDeaths"):
                    rawdata = request["data"][i][stat]
                    if isinstance(rawdata, str):
                        if stat == "country" and confvalues["general"]["countryFlags"]:
                            data = getCountryFlag(request["data"][i][stat]) + rawdata
                        else:
                            data = rawdata
                    else:
                        if rawdata == round(rawdata):
                            data = str(rawdata)
                        else:
                            data = f"{rawdata:.2f}"
                    print(f" | {data:{widths[stat]}}", end="")
                print()
        print(f"\nTotal country count: {countryCount}\n")

        entertocontinue()
        rmc.menu()

    @staticmethod
    def playerstats():
        print("Enter the " + c.aqua + "player name" + c.reset + ":")
        player = input("> ")

        if player == "exit" or player == "0":
            rmc.menu()

        try:
            playerusernamefixed = fixusernamecase(player)
        except KeyError:
            cls()
            print(c.red + "Error: A player going by this username does not exist." + c.reset)
            rmc.playerstats()

        playeruuid = usernametouuid(playerusernamefixed)

        request4, status4 = getapi("https://api.retromc.org/api/v1/statistics/player?uuid=" + playeruuid)

        if "error" in request4 and request4["error"] == True and "message" in request4 and request4["message"] == "No statistics found for that player":
            cls()
            print(c.red + "Error: This player has not played on RetroMC." + c.reset)
            rmc.playerstats()

        request5 = request4["stats"]
        request, status = getapi("https://statistics.retromc.org/api/online?username=" + playerusernamefixed)

        print("\nDisplaying " + c.aqua + "player statistics" + c.reset + ".\n")

        print("Name: " + playerusernamefixed)
        print("Player UUID: " + playeruuid)

        if request5["groups"][0] == "wanderer":
            rank = ccparser("&8[&7Wanderer&8]")
        elif request5["groups"][0] == "citizen":
            rank = ccparser("&f[&aCitizen&f] &f(Regular)")
        elif request5["groups"][0] == "trusted":
            rank = ccparser("&6[&aCitizen&6] &f(Gold)")
        elif request5["groups"][0] == "diamondcitizen":
            rank = ccparser("&b[&aCitizen&b] &f(Diamond)")
        elif request5["groups"][0] == "hero":
            rank = ccparser("&f[&2Hero&f]")
        elif request5["groups"][0] == "legend":
            rank = ccparser("&f[&9Legend&f]")
        elif request5["groups"][0] == "mystic":
            rank = ccparser("&f[&bMystic&f]")
        elif request5["groups"][0] == "donator":
            rank = ccparser("&8[&cDonator&8]")
        elif request5["groups"][0] == "donator+":
            rank = ccparser("&8[&cDonator&4+&8]")
        elif request5["groups"][0] == "donatorplusplus":
            rank = ccparser("&8[&cDonator&4++&8]")
        elif request5["groups"][0] == "trooper":
            rank = ccparser("&d[trooper]")
        elif request5["groups"][0] == "helper":
            rank = ccparser("&f[&3Helper&f]")
        elif request5["groups"][0] == "trial":
            rank = ccparser("&f[&aTrial Helper&f]")
        elif request5["groups"][0] == "moderator":
            rank = ccparser("&f[&6Moderator&f]")
        elif request5["groups"][0] == "admin":
            rank = ccparser("&f[&4Admin&f]")
        elif request5["groups"][0] == "developer":
            rank = ccparser("&f[&cDeveloper&f]")
        else:
            rank = request5["groups"][0]

        print("Rank: " + rank)
        print("Note: \"Real\" rank shown here, not user prefix set with /prefix")
        print("Balance: $" + str(round(printifexistsinlist(request5, "money"), 2)))

        print("\nOnline: " + str(request["online"]))

        if confvalues["general"]["countryFlags"]:
            print("GeoIP country code (can be inaccurate): ", end="")
            try:
                print(getCountryFlag(request5["country"]) + request5["country"])
            except:
                print("Missing data :(")
        else:
            print("GeoIP country code (can be inaccurate): " + str(printifexistsinlist(request5, "country", "Missing data :(")))

        print("\nPlaytime: " + str(round(request5["playTime"] / 60 / 60, 2)) + " hours")
        print("First join: " + unixtimetotime(request5["firstJoin"]))
        print("Last join: " + unixtimetotime(request5["lastJoin"]))
        print("Join count: " + str(printifexistsinlist(request5, "joinCount")))

        print("\nTrust level: " + str(printifexistsinlist(request5, "trustLevel")))
        print("Trust score: " + str(round(printifexistsinlist(request5, "trustScore"), 2)))

        print("\nBlocks traveled: " + str(printifexistsinlist(request5, "metersTraveled")) + " blocks")
        print("Blocks broken: " + str(printifexistsinlist(request5, "blocksDestroyed")))
        print("Blocks placed: " + str(printifexistsinlist(request5, "blocksPlaced")))
        print("Deaths: " + str(printifexistsinlist(request5, "playerDeaths")))
        print("Players killed: " + str(printifexistsinlist(request5, "playersKilled")))
        print("Mobs killed: " + str(printifexistsinlist(request5, "creaturesKilled")))
        print("Items dropped: " + str(printifexistsinlist(request5, "itemsDropped")))

        print("\nSpleef statistics:")

        print("Matches played: " + str(printifexistsinlist(request5, "gamemaster_spleef_games_played")))
        print("Victories: " + str(printifexistsinlist(request5, "gamemaster_spleef_games_won")))
        print("Matches spectated: " + str(printifexistsinlist(request5, "gamemaster_spleef_matches_spectated")))
        print("Snow blocks broken: " + str(printifexistsinlist(request5, "gamemaster_spleef_blocks_broken")))
        print("Snowballs thrown: " + str(printifexistsinlist(request5, "gamemaster_spleef_snowballs_thrown")) + "\n")

        try:
            if request["x"] == 0 and request["y"] == 0 and request["z"] == 0:
                print("Coordinates: Unknown, player's coordinates are hidden")
            else:
                x = str(request["x"])
                y = str(request["y"])
                z = str(request["z"])

                print("Coordinates: X: " + x + ", Y: " + y + ", Z: " + z)
                if confvalues["general"]["showLocationMaps"] == True:
                    rmc.locationMap(playerusernamefixed, int(x), int(y), int(z))
        except:
            print("Coordinates: Player is offline")

        request2, status2 = getapi("https://statistics.retromc.org/api/bans?uuid=" + str(playeruuid))

        print("\nCurrently banned: " + str(request2["banned"]))
        
        if len(request2["bans"]) == 0:
            print("Ban history: Player has never been banned")
        else:
            print("Ban history:")
            for i in range(len(request2["bans"])):
                banreason = request2["bans"][i]["reason"]

                # remove trailing space on some ban reasons
                if banreason[len(banreason) - 1] == " ":
                    banreason = banreason[:-1]

                print("\nBanned for \"" + banreason + "\" by " + request2["bans"][i]["admin"][0])

                print("Pardoned: " + str(request2["bans"][i]["pardoned"]) + ", Ban issue date: " + unixtimetotime(request2["bans"][i]["date"]))

        request3, status3 = getapi("https://statistics.retromc.org/api/user_villages?uuid=" + str(playeruuid))

        novillages = False
        if request3["status"] == False and request3["message"] == "no villages for this user":
            novillages = True

        print("\nOwner of villages: ", end="")
        if novillages == True or len(request3["data"]["owner"]) == 0:
            print("None :(")
        else:
            print("")
            for i in range(len(request3["data"]["owner"])):
                print(request3["data"]["owner"][i]["village"] + " (" + request3["data"]["owner"][i]["village_uuid"] + ")")

        print("\nAssistant of villages: ", end="")
        if novillages == True or len(request3["data"]["assistant"]) == 0:
            print("None :(")
        else:
            print("")
            for i in range(len(request3["data"]["assistant"])):
                print(request3["data"]["assistant"][i]["village"] + " (" + request3["data"]["assistant"][i]["village_uuid"] + ")")

        print("\nMember of villages: ", end="")
        if novillages == True or len(request3["data"]["member"]) == 0:
            print("None :(")
        else:
            print("")
            for i in range(len(request3["data"]["member"])):
                print(request3["data"]["member"][i]["village"] + " (" + request3["data"]["member"][i]["village_uuid"] + ")")
        
        print("\nView on J-Stats:\nhttps://statistics.retromc.org/player/" + playeruuid)

        entertocontinue()
        rmc.menu()

    @staticmethod
    def leaderboard():
        print("Please select a " + c.aqua + "statistic type " + c.reset + "to view its leaderboard.\n")

        print(c.aqua + "1) " + c.reset + "blocksPlaced")
        print(c.aqua + "2) " + c.reset + "blocksDestroyed")
        print(c.aqua + "3) " + c.reset + "metersTraveled")
        print(c.aqua + "4) " + c.reset + "itemsDropped")
        print(c.aqua + "5) " + c.reset + "playerDeaths")
        print(c.aqua + "6) " + c.reset + "playersKilled")
        print(c.aqua + "7) " + c.reset + "creaturesKilled")
        print(c.aqua + "8) " + c.reset + "joinCount")
        print(c.aqua + "9) " + c.reset + "playTime")
        print(c.aqua + "10) " + c.reset + "trustLevel")
        print(c.aqua + "11) " + c.reset + "trustScore")
        #print(c.aqua + "12) " + c.reset + "money") #HIDDEN: API doesn't exist
        print(c.aqua + "0) " + c.reset + "exit\n")

        choose = input("> ").lower()

        dataprefix = ""
        datasuffix = ""

        if choose == "1" or choose == "blocksplaced":
            cls()
            stattype = "blocksPlaced"
            datasuffix = " blocks"
        elif choose == "2" or choose == "blocksdestroyed":
            cls()
            stattype = "blocksDestroyed"
            datasuffix = " blocks"
        elif choose == "3" or choose == "meterstraveled":
            cls()
            stattype = "metersTraveled"
            datasuffix = " meters"
        elif choose == "4" or choose == "itemsdropped":
            cls()
            stattype = "itemsDropped"
            datasuffix = " items"
        elif choose == "5" or choose == "playerdeaths":
            cls()
            stattype = "playerDeaths"
            datasuffix = " deaths"
        elif choose == "6" or choose == "playerskilled":
            cls()
            stattype = "playersKilled"
            datasuffix = " kills"
        elif choose == "7" or choose == "creatureskilled":
            cls()
            stattype = "creaturesKilled"
            datasuffix = " kills"
        elif choose == "8" or choose == "joincount":
            cls()
            stattype = "joinCount"
            datasuffix = " joins"
        elif choose == "9" or choose == "playtime":
            cls()
            stattype = "playTime"
        elif choose == "10" or choose == "trustlevel":
            cls()
            stattype = "trustLevel"
            dataprefix = "Level "
        elif choose == "11" or choose == "trustscore":
            cls()
            stattype = "trustScore"
            dataprefix = "Score "
        elif choose == "12" or choose == "money":
            cls()
            stattype = "money"
            dataprefix = "$"
        elif choose == "0" or choose == "exit":
            rmc.menu()
        else:
            cls()
            print(c.red + "Error: Invalid statistic type!" + c.reset)
            rmc.leaderboard()

        request, status = getapi("https://api.retromc.org/api/v1/statistics/leaderboard?key=" + stattype + "&limit=25")

        print("Leaderboard for " + c.aqua + stattype + c.reset + ":")

        if stattype == "playTime":
            for i in range(len(request["entries"])):
                print(str(i + 1) + ". " + request["entries"][i]["username"] + " = " + str(round(request["entries"][i]["value"] / 60 / 60, 2)) + " hours (" + str(round(request["entries"][i]["value"] / 60, 2)) + " minutes)")
        else:
            for i in range(len(request["entries"])):
                print(str(i + 1) + ". " + request["entries"][i]["username"] + " = "  + dataprefix + str(request["entries"][i]["value"]) + datasuffix)

        # the chart
        if confvalues["general"]["showCharts"] == True:
            chartWidth = getTerminalWidth()
            maxUsernameLength = 0
            maxValue = request["entries"][0]["value"]
            showTitle = True
            for i in range(len(request["entries"])):
                if i == 10:
                    break
                if maxUsernameLength < len(request["entries"][i]["username"]):
                    maxUsernameLength = len(request["entries"][i]["username"])
                
            print("\nChart:")
            print(c.aqua + "\u250c" + c.reset + "\u2500"*(chartWidth-2) + c.aqua + "\u2510" + c.reset)
            if showTitle:
                print("\u2502" + f'{"LEADERBOARD FOR " + camelCaseToNormal(stattype).upper():^{chartWidth-2}}' + "\u2502")
                print("\u251c" + "\u2500"*(chartWidth-2) + "\u2524")
            for i in range(len(request["entries"])):
                if i == 10:
                    break
                if i != 0:
                    print("\u2502" + " "*(chartWidth-2) + "\u2502")
                length = round((request["entries"][i]["value"]/maxValue)*(chartWidth-5-maxUsernameLength))
                print("\u2502" + f' {request["entries"][i]["username"]:{maxUsernameLength}} ' + "\u2588"*length + " "*(chartWidth-4-maxUsernameLength-length) + "\u2502")
            print(c.aqua + "\u2514" + c.reset + "\u2500"*(chartWidth-2) + c.aqua + "\u2518" + c.reset)

        entertocontinue("\nPress " + c.aqua + "ENTER" + c.reset + " to return to leaderboard menu.\n")
        cls()
        rmc.leaderboard()
    
    @staticmethod
    def capes():
        print("Enter the " + c.aqua + "player name" + c.reset + ":")
        player = input("> ")

        if player == "exit" or player == "0":
            rmc.menu()

        try:
            playerusernamefixed = fixusernamecase(player)
        except KeyError:
            cls()
            print(c.red + "Error: A player going by this username does not exist." + c.reset)
            rmc.capes()

        playeruuid = usernametouuid(playerusernamefixed)

        request = requests.get("https://skins.legacyminecraft.com/api/cape/" + playerusernamefixed)

        if request.status_code == 200:
            print("Name: " + playerusernamefixed)
            print("Player UUID: " + playeruuid)
            print("\nBetaEvo cape: " + c.aqua + "Yes" + c.reset)

            if platform.system() == "Windows":
                capepath = confpath + "capes\\" + playerusernamefixed + "_cape.png"
            else:
                capepath = confpath + "capes/" + playerusernamefixed + "_cape.png"

            image = open(capepath, "wb")
            image.write(request.content)
            image.close()

            print("\nCape has been saved to " + c.aqua + capepath + c.reset)

            entertocontinue()
            rmc.menu()
        else:
            cls()
            print(c.red + "Error: This user is not wearing a BetaEvo cape." + c.reset)
            rmc.capes()

    @staticmethod
    def menu():
        cls()

        while True:
            print(latestversionstr, end="")

            welcomescreen()

            print(c.aqua + "RetroMC" + c.reset + " menu\n")

            print(c.aqua + "1) " + c.reset + "playerlist")
            print(c.aqua + "2) " + c.reset + "chat")
            print(c.aqua + "3) " + c.reset + "villagelist")
            print(c.aqua + "4) " + c.reset + "villagedetails")
            print(c.aqua + "5) " + c.reset + "playerstats")
            print(c.aqua + "6) " + c.reset + "leaderboard")
            print(c.aqua + "7) " + c.reset + "capes")
            print(c.aqua + "8) " + c.reset + "nationlist")
            print(c.aqua + "9) " + c.reset + "nationdetails")
            print(c.aqua + "10) " + c.reset + "countries")
            print(c.aqua + "11) " + c.reset + "trades")
            print(c.aqua + "0) " + c.reset + "exit")

            print("\nThis program is still a work in progress, report issues to SvGaming")

            choose = input("> ").lower()

            if choose == "1" or choose == "playerlist":
                cls()
                rmc.playerlist()
            elif choose == "2" or choose == "chat":
                cls()
                rmc.chat()
            elif choose == "3" or choose == "villagelist":
                cls()
                rmc.villagelist()
            elif choose == "4" or choose == "villagedetails":
                cls()
                rmc.villagedetails()
            elif choose == "5" or choose == "playerstats":
                cls()
                rmc.playerstats()
            elif choose == "6" or choose == "leaderboard":
                cls()
                rmc.leaderboard()
            elif choose == "7" or choose == "capes":
                cls()
                rmc.capes()
            elif choose == "8" or choose == "nationlist":
                cls()
                rmc.nationlist()
            elif choose == "9" or choose == "nationdetails":
                cls()
                rmc.nationdetails()
            elif choose == "10" or choose == "countries":
                cls()
                rmc.countries()
            elif choose == "11" or choose == "trades":
                cls()
                rmc.trades()
            elif choose == "0" or choose == "exit":
                main()
            else:
                cls()
                print(c.red + "Error: Invalid option!" + c.reset)

    @staticmethod
    def locationMap(name, x, y, z, world="nothin", compassChar="\u253c"):
        mapWidth = getTerminalWidth()
        title = f"LOCATION OF {name.upper()}"
        if (len(title) + len(str(x)) + len(str(y)) + len(str(z)) + 19) <= mapWidth:
            bigMap = True
            actualMapWidth = mapWidth - 8
            mapHeight = mapWidth // 4
            actualMapHeight = mapHeight - 6
            print(c.aqua + "\u250c" + c.reset + "\u2500"*(mapWidth-(17+len(str(x))+len(str(y))+len(str(z)))) + "\u252c" + "\u2500"*(len(str(x))+4) + "\u252c" + "\u2500"*(len(str(y))+4) + "\u252c" + "\u2500"*(len(str(z))+4) + c.aqua + "\u2510" + c.reset)
            print("\u2502 " + f'{title:{mapWidth-(19+len(str(x))+len(str(y))+len(str(z)))}}' + " \u2502 X=" + str(x) + " \u2502 Y=" + str(y) + " \u2502 Z=" + str(z) + " \u2502")
            print("\u251c" + "\u2500"*5 + "\u252c" + "\u2500"*(mapWidth-(23+len(str(x))+len(str(y))+len(str(z)))) + "\u2534" + "\u2500"*(len(str(x))+4) + "\u2534" + "\u2500"*(len(str(y))+4) + "\u2534" + "\u2500"*(len(str(z))+4) + "\u2524")
        else:
            bigMap = False
            actualMapWidth = mapWidth - 2
            mapHeight = mapWidth // 2
            actualMapHeight = mapHeight - 4
            print(c.aqua + "\u250c" + c.reset + "\u2500"*(mapWidth-2) + c.aqua + "\u2510" + c.reset)
            print("\u2502 " + f'{title:{mapWidth-4}}' + " \u2502")
            print("\u251c" + "\u2500"*(mapWidth-2) + "\u2524")
        Xcol = round((x/30000)*(actualMapWidth/2))+(round(actualMapWidth/2))
        Xline = round((z/30000)*(actualMapHeight/2))+(round(actualMapHeight/2))
        if Xcol > actualMapWidth:
            Xcol = actualMapWidth
        elif Xcol < 0:
            Xcol = 1
        if Xline > actualMapHeight:
            Xline = actualMapHeight
        elif Xline < 0:
            Xline = 1
        midPoint = (round(actualMapWidth/2), round(actualMapHeight/2))
        if bigMap == True:
            if world == "retromc":
                shortWorldName = "RMC"
            elif world == "skylands":
                shortWorldName = "SKY"
            elif world == "retromc_nether":
                shortWorldName = "NTH"
            elif world == "farlands":
                shortWorldName = "FAR"
            else:
                shortWorldName = "???"
                #print(world)
            sideMarkerSpacing = round(actualMapHeight/6)
            sideMarkers = (1, midPoint[1]-(2*sideMarkerSpacing), midPoint[1]-sideMarkerSpacing, midPoint[1], midPoint[1]+sideMarkerSpacing, midPoint[1]+(2*sideMarkerSpacing), actualMapHeight)
            #print(sideMarkers)
            bottomMarkerSpacing = round(actualMapWidth/6)
            bottomMarkers = (1, midPoint[0]-(2*bottomMarkerSpacing), midPoint[0]-bottomMarkerSpacing, midPoint[0], midPoint[0]+bottomMarkerSpacing, midPoint[0]+(2*bottomMarkerSpacing), actualMapWidth)
            sideMarkerCounter = -3
            for i in range(actualMapHeight):
                if i+1 in sideMarkers:
                    firstPart = "\u2502" + f'{sideMarkerCounter*10:>4}' + "K" + "\u2524"
                    sideMarkerCounter += 1
                else:
                    firstPart = "\u2502     \u2502"
                secondPart = ""
                secondPartList = []
                for character in " "*actualMapWidth + "\u2502":
                    secondPartList.append(character)
                if i == 0:
                    secondPartList[actualMapWidth-4] = c.aqua + "N" + c.reset
                if i == 1:
                    secondPartList[actualMapWidth-4] = c.aqua + "\u2502" + c.reset
                if i == 2:
                    secondPartList[actualMapWidth-6] = "W"
                    secondPartList[actualMapWidth-5] = "\u2500"
                    secondPartList[actualMapWidth-4] = compassChar
                    secondPartList[actualMapWidth-3] = "\u2500"
                    secondPartList[actualMapWidth-2] = "E"
                if i == 3:
                    secondPartList[actualMapWidth-4] = "\u2502"
                if i == 4:
                    secondPartList[actualMapWidth-4] = "S"
                if i+1 == midPoint[1]:
                    secondPartList[midPoint[0]-1] = "+"
                if i+1 == Xline:
                    secondPartList[Xcol-1] = c.red + "X" + c.reset
                for part in secondPartList:
                    secondPart += part
                print(firstPart + secondPart)
            XaxisList = []
            for ThisIsTheXaxis in "\u251c" + "\u2500"*5 + "\u253c" + "\u2500"*actualMapWidth + "\u2524":
                XaxisList.append(ThisIsTheXaxis)
            for counter in range(actualMapWidth):
                if counter+1 in bottomMarkers:
                    XaxisList[counter+7] = "\u252c"
            Xaxis = ""
            for part in XaxisList:
                Xaxis += part
            print(Xaxis)
            firstPart = f"\u2502 {shortWorldName} \u2502"
            secondPartList = []
            for char in " "*actualMapWidth + "\u2502":
                secondPartList.append(char)
            counter = -3
            for index in range(actualMapWidth):
                if index+1 in bottomMarkers:
                    if counter > 0:
                        secondPartList[index-2] = str(counter*10)[0]
                        secondPartList[index-1] = str(counter*10)[1]
                        secondPartList[index] = "K"
                    elif counter < 0:
                        secondPartList[index] = str(counter*10)[0]
                        secondPartList[index+1] = str(counter*10)[1]
                        secondPartList[index+2] = str(counter*10)[2]
                        secondPartList[index+3] = "K"
                    else:
                        secondPartList[index] = "0"
                    counter += 1
            secondPart = ""
            for part in secondPartList:
                secondPart += part
            print(firstPart + secondPart)
            print(c.aqua + "\u2514" + c.reset + "\u2500"*5 + "\u2534" + "\u2500"*(mapWidth-8) + c.aqua + "\u2518" + c.reset)
        else:
            for i in range(actualMapHeight):
                midPartList = []
                for char in " "*actualMapWidth:
                    midPartList.append(char)
                if i+1 == midPoint[1]:
                    midPartList[midPoint[0]-1] = "+"
                if i+1 == Xline:
                    midPartList[Xcol-1] = c.red + "X" + c.reset
                midPart = ""
                for char in midPartList:
                    midPart += char
                print("\u2502" + midPart + "\u2502")
            print(c.aqua + "\u2514" + c.reset + "\u2500"*actualMapWidth + c.aqua + "\u2518" + c.reset)

    @staticmethod
    def showActivityPayoutChart(name, activity, payments, sortedWeeks):
        # Debugging
        '''
        print("-----")
        print(name)
        print("-----")
        print(activity)
        print("-----")
        print(payments)
        print("-----")
        print(sortedWeeks)
        print("-----")
        '''
        # Preparation
        #   Money
        maxMoney = 0
        for week in payments:
            pm = payments.get(week)
            if pm > maxMoney:
                maxMoney = int(pm)
        maxMoneyForChart = round(maxMoney, int(f"-{len(str(maxMoney))-1}"))
        if maxMoneyForChart < maxMoney:
            moneyNumberList = list(str(maxMoneyForChart))
            chartMoneyStringNumber = ""
            for index, digit in enumerate(moneyNumberList):
                if index == 0:
                    chartMoneyStringNumber += str(int(digit)+1)
                else:
                    chartMoneyStringNumber += digit
            maxMoneyForChart = int(chartMoneyStringNumber)
        scaleDifference = maxMoneyForChart // 5
        moneyScaleParts = []
        moneyScaleParts.append(maxMoneyForChart)
        for i in range(4):
            moneyScaleParts.append(maxMoneyForChart-((i+1)*scaleDifference))
        moneyScaleParts.append(0)
        #   Activity
        maxActivity = 0
        for week in activity:
            thisActivity = activity.get(week)
            if thisActivity > maxActivity:
                maxActivity = round(thisActivity)
        maxActivityForChart = round(maxActivity, (len(str(maxActivity))-1)*-1)
        if maxActivityForChart < maxActivity:
            activityNumberList = list(str(maxActivityForChart))
            chartActivityStringNumber = ""
            for index, digit in enumerate(activityNumberList):
                if index == 0:
                    chartActivityStringNumber += str(int(digit)+1)
                else:
                    chartActivityStringNumber += digit
            maxActivityForChart = int(chartActivityStringNumber)
        activityScaleDifference = maxActivityForChart // 5
        activityScaleParts = []
        activityScaleParts.append(maxActivityForChart)
        for i in range(4):
            activityScaleParts.append(maxActivityForChart-((i+1)*activityScaleDifference))
        activityScaleParts.append(0)
        # Chart
        chartWidth = getTerminalWidth()
        OverallSpace = chartWidth-(len(str(maxMoneyForChart))+7)
        printableWeekAmount = (OverallSpace+5)//10
        weeksToPrint = sortedWeeks[1:]
        while len(weeksToPrint) > printableWeekAmount:
            weeksToPrint.pop()
        weeksToPrint.reverse()
        
        print(c.aqua + "\u2554" + c.reset + "\u2550"*(chartWidth-2) + c.aqua + "\u2557" + c.reset)
        print("\u2551" + f'{"WEEKLY PAYOUTS OF " + name.upper():^{chartWidth-2}}' + "\u2551")
        print("\u2560" + "\u2550"*(chartWidth-2) + "\u2563")
        for i in range(len(moneyScaleParts)):
            moneyScaleParts[i] = "$"+str(moneyScaleParts[i])
        scaleCounter = 0
        for i in range(11):
            if i % 2 == 0:
                if i == 0:
                    leftChar = "\u252c"
                    rightChar = "\u2510"
                elif i == 10:
                    leftChar = "\u2534"
                    rightChar = "\u2518"
                else:
                    leftChar = "\u253c"
                    rightChar = "\u2524"
                firstPart = "\u2551" + f'{moneyScaleParts[scaleCounter]:>{len(str(maxMoneyForChart))+1}}' + leftChar
                midPart = "\u2500"*(chartWidth-len(str(maxMoneyForChart))-5)
                lastPart = rightChar + "\u2551"
                scaleCounter += 1
            else:
                firstPart = "\u2551" + " "*(len(str(maxMoneyForChart))+1) + "\u2502"
                midPart = " "*(chartWidth-len(str(maxMoneyForChart))-5)
                lastPart = "\u2502\u2551"
            midPartList = list(midPart)
            NumberList = []
            for index in range(1, 21):
                NumberList.append(index)
            NumberList.reverse()
            for index, week in enumerate(weeksToPrint):
                try:
                    amount = (payments.get(week) / maxMoneyForChart) * 20
                except:
                    continue
                if i == 10:
                    if round(amount) > 0:
                        for point in range(5):
                            midPartList[1+point+index*10] = "\u2580" # half block up
                else:
                    if round(amount) == NumberList[i*2]:
                        for point in range(5):
                            midPartList[1+point+index*10] = "\u2584" # half block down
                    elif round(amount) > NumberList[i*2]:
                        for point in range(5):
                            midPartList[1+point+index*10] = "\u2588" # full block
            midPart = ""
            for char in midPartList:
                    midPart += char
            print(firstPart + midPart + lastPart)
        firstPart = "\u2551 " + " "*(len(str(maxMoneyForChart))+2)
        midPartKinda = weeksToPrint[0][2:].replace("-", "")
        lastPart = "\u2551"
        for week in weeksToPrint[1:]:
            midPartKinda += " "*5
            midPartKinda += week[2:].replace("-", "")
        print(firstPart + f'{midPartKinda:{chartWidth-len(str(maxMoneyForChart))-5}}' + lastPart)
        print(c.aqua + "\u255a" + c.reset + "\u2550"*(chartWidth-2) + c.aqua + "\u255d" + c.reset)

rmc = RetroMC()

class BetaMC:
    @staticmethod
    def playerlist():
        request, status = getapi("https://api.betamc.org/api/v1/server/players")

        print("There are " + c.aqua + str(request["online"]) + c.reset + " out of a maximum " + c.aqua + str(request["max"]) + c.reset + " players online.\n\nOutput format:")
        print("Rank | Username | UUID\n")

        for i in range(0, len(request["players"])):
            listfmt = "{rank} | {name} | {uuid}"

            print(listfmt.format(
                rank = ccparser(request["players"][i]["prefix"]),
                name = request["players"][i]["name"], 
                uuid = request["players"][i]["uuid"],
            ))


        request, status = getapi("https://api.betamc.org/api/v1/server/stats")
        print("\nTotal unique players: " + str(request["unique_players"]))
        print("Total economy size: $" + str(round(request["economy_size"], 2)))
        print("Total playtime: " + str(round(request["total_playtime"] / 1000 / 60 / 60, 2)) + " hours")

        entertocontinue()
        bmc.menu()

    @staticmethod
    def playerstats():
        print("Enter the " + c.aqua + "player name or dashed UUID" + c.reset + ":")
        player = input("> ")

        if player == "exit" or player == "0":
            bmc.menu()

        request, status = getapi("https://api.betamc.org/api/v1/player/" + player)

        if status == 404:
            cls()
            print(c.red + "Error: This player has not played on BetaMC." + c.reset)
            bmc.playerstats()

        print("\nDisplaying " + c.aqua + "player statistics" + c.reset + ".\n")

        print("Name: " + request["name"])
        print("Player UUID: " + request["uuid"])
        print("Rank: " + ccparser(request["prefix"]))
        print("Balance: $" + str(round(request["balance"], 2)))

        print("\nOnline: " + str(request["online"]))

        print("\nPlaytime: " + str(round(request["playtime"] / 1000 / 60 / 60, 2)) + " hours")
        print("First join: " + unixtimetotime(request["first_join"] / 1000))
        print("Last join: " + unixtimetotime(request["last_join"] / 1000))

        print("\nOverall score: " + str(round(request["overall"], 2)))

        print("\nBlocks traveled: " + str(int(request["blocks_traveled"])))
        print("Blocks broken: " + str(request["blocks_broken"]))
        print("Blocks placed: " + str(request["blocks_placed"]))
        print("Deaths: " + str(request["deaths"]))
        print("Players killed: " + str(request["players_killed"]))
        print("Mobs killed: " + str(request["mobs_killed"]))
        print("Damage dealt: " + str(request["damage_dealt"]))
        print("Damage taken: " + str(request["damage_taken"]))

        entertocontinue()
        bmc.menu()
    
    @staticmethod
    def printleaderboardpage(stattype, page, dataprefix, datasuffix):
        request, status = getapi("https://api.betamc.org/api/v1/leaderboard?category=" + stattype + "&page=" + str(page - 1))
        print("Leaderboard for " + c.aqua + stattype + c.reset + ", page " + c.aqua + str(page) + c.reset + " / " + c.aqua + str(request["pages"]) + c.reset + ":")

        if stattype == "playtime":
            for i in range(len(request["players"])):
                print(str((i + 1) + ((page - 1) * 10)) + ". " + request["players"][i]["name"] + " = " + str(round(request["players"][i][stattype] / 1000 / 60 / 60, 2)) + " hours (" + str(round(request["players"][i][stattype] / 1000 / 60, 2)) + " minutes)")
        else:
           for i in range(len(request["players"])):
                print(str((i + 1) + ((page - 1) * 10)) + ". " + request["players"][i]["name"] + " = "  + dataprefix + str(round(request["players"][i][stattype], 2)) + datasuffix)

        return int(request["pages"])

    @staticmethod
    def leaderboard():
        print("Please select a " + c.aqua + "statistic type " + c.reset + "to view its leaderboard.\n")

        print(c.aqua + "1) " + c.reset + "overallScore")
        print(c.aqua + "2) " + c.reset + "playtime")
        print(c.aqua + "3) " + c.reset + "balance")
        print(c.aqua + "4) " + c.reset + "blocksPlaced")
        print(c.aqua + "5) " + c.reset + "blocksBroken")
        print(c.aqua + "6) " + c.reset + "blocksTraveled")
        print(c.aqua + "7) " + c.reset + "playersKilled")
        print(c.aqua + "8) " + c.reset + "mobsKilled")
        print(c.aqua + "9) " + c.reset + "deaths")
        print(c.aqua + "10) " + c.reset + "damageDealt")
        print(c.aqua + "11) " + c.reset + "damageTaken")
        print(c.aqua + "0) " + c.reset + "exit\n")

        choose = input("> ").lower()

        dataprefix = ""
        datasuffix = ""

        if choose == "1" or choose == "overallScore":
            stattype = "overall"
            datasuffix = " points"
        elif choose == "2" or choose == "playtime":
            stattype = "playtime"
        elif choose == "3" or choose == "balance":
            stattype = "balance"
            dataprefix = "$"
        elif choose == "4" or choose == "blocksplaced":
            stattype = "blocks_placed"
            datasuffix = " blocks"
        elif choose == "5" or choose == "blocksbroken":
            stattype = "blocks_broken"
            datasuffix = " blocks"
        elif choose == "6" or choose == "blockstraveled":
            stattype = "blocks_traveled"
            datasuffix = " blocks"
        elif choose == "7" or choose == "playerskilled":
            stattype = "players_killed"
            datasuffix = " kills"
        elif choose == "8" or choose == "mobskilled":
            stattype = "mobs_killed"
            datasuffix = " kills"
        elif choose == "9" or choose == "deaths":
            stattype = "deaths"
            datasuffix = " deaths"
        elif choose == "10" or choose == "damagedealt":
            stattype = "damage_dealt"
            datasuffix = " damage"
        elif choose == "11" or choose == "damagetaken":
            stattype = "damage_taken"
            datasuffix = " damage"
        elif choose == "0" or choose == "exit":
            bmc.menu()
        else:
            cls()
            print(c.red + "Error: Invalid statistic type!" + c.reset)
            bmc.leaderboard()

        invalidinputdecerrstr = c.red + "Error: Invalid input (cannot decrement to page below 1)!" + c.reset
        page = 1

        cls()
        while True: 
            maxpages = bmc.printleaderboardpage(stattype, page, dataprefix, datasuffix)

            print("\nTo select a leaderboard " + c.aqua + "page" + c.reset + ", type the " + c.aqua + "page number" + c.reset + " or alternatively " + c.aqua + "+ " + c.reset + "or" + c.aqua + " -" + c.reset + " to increment/decrement the page.")
            print("Press " + c.aqua + "ENTER" + c.reset + " to return to the main leaderboard menu.\n")

            choosepage = input("> ").lower()
            oldpage = page

            if choosepage == "" or choosepage == "exit" or choosepage == "0":
                cls()
                bmc.leaderboard()
                break
            elif choosepage.isdigit() == True:
                # isdigit rules out negative numbers, added this check in case i overlooked something
                if int(choosepage) > 0: 
                    page = int(choosepage)
                    cls()
                else: 
                    cls()
                    print(invalidinputdecerrstr)
            elif choosepage == "+":
                page += 1
                cls()
            elif choosepage == "-":
                if (page - 1) > 0:
                    page -= 1
                    cls()
                else:
                    cls()
                    print(invalidinputdecerrstr)

            else:
                cls()
                print(c.red + "Error: Invalid input!" + c.reset)

            if page > maxpages:
                cls()
                print(c.red + "Error: Invalid input (page number too high)!\nNote that the max page number amount can desynchronize if the program is left idle for a long time. In this case rerunning the same query should now work." + c.reset)
                page = oldpage

        cls()
        bmc.leaderboard()

    @staticmethod
    def menu():
        cls()

        while True:
            print(latestversionstr, end="")

            welcomescreen()

            print(c.aqua + "BetaMC" + c.reset + " menu\n")

            print(c.aqua + "1) " + c.reset + "playerlist")
            print(c.aqua + "2) " + c.reset + "playerstats")
            print(c.aqua + "3) " + c.reset + "leaderboard")
            print(c.aqua + "0) " + c.reset + "exit")

            print("\nThis program is still a work in progress, report issues to SvGaming")

            choose = input("> ").lower()

            if choose == "1" or choose == "playerlist":
                cls()
                bmc.playerlist()
            if choose == "2" or choose == "playerstats":
                cls()
                bmc.playerstats()
            if choose == "3" or choose == "leaderboard":
                cls()
                bmc.leaderboard()
            elif choose == "0" or choose == "exit":
                main()
            else:
                cls()
                print(c.red + "Error: Invalid option!" + c.reset)

bmc = BetaMC()

def serverping():
    print(c.yellow + "WARNING: This feature has very questionable accuracy." + c.reset)

    print("Enter the " + c.aqua + "server IP" + c.reset + " (leave blank for " + c.aqua + "mc.retromc.org" + c.reset + "): ")
    ip = input("> ")

    if ip == "exit" or ip == "0":
        main()
    
    if ip == "":
        ip = "mc.retromc.org"
    
    timedout = False
    pingattempts = 5
    pingresultlist = []
    
    print("\nPinging " + ip + " " + c.aqua + str(pingattempts) + c.reset + " times:\n")

    for i in range(pingattempts):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)

        try:
            start_time = time.time()

            s.connect((ip, 25565))

            ping = time.time() - start_time
            pingresultlist.append(ping)
            print("Ping " + str(i + 1) + " to " + ip + ": " + c.aqua + str(round(ping * 1000, 2)) + c.reset + " ms")

            s.shutdown(socket.SHUT_RDWR)
            s.close()
        except TimeoutError:
            print("Ping " + str(i + 1) + " to " + ip + ": " + c.red + "Timed out" + c.reset)
            timedout = True
        except socket.gaierror:
            cls()
            print(c.red + "Error: Unknown server hostname." + c.reset)
            serverping()

    try:
        print("\nAverage ping: " + c.aqua + str(round(sum(pingresultlist) / len(pingresultlist) * 1000, 2)) + c.reset + " ms")
    except ZeroDivisionError:
        print("\nAverage ping: " + c.red + "All pings timed out. Did you enter the right IP?" + c.reset)

    if timedout:
        print(c.yellow + "\nNOTE: When testing ping multiple times quickly in a row timeouts can start to appear.\nWait a bit and try again." + c.reset)
    
    entertocontinue()
    main()

def loadingscreen(totalcount, current):
    print("\rLoading server information... (" + c.aqua + str(round(current / totalcount * 100, 1)) + "%" + c.reset + ")", end = "", flush = True)

def sortbycount(infoapi):
    return infoapi["count"]

def ltthread(stopevent, init = False):
    while True:
        if init == True:
            loadingscreen(1, 0)

        if stopevent.is_set():
            break
        request, status = getapi("https://servers.legacyminecraft.com/api/getStats")

        if init == True:
            totalrequests = request["totalServers"] + 2
            loadingscreen(totalrequests, 2)

        if stopevent.is_set():
            break
        request2, status2 = getapi("https://servers.legacyminecraft.com/api/getGlobalHistory")
        
        serverlist = []
        for i in range(len(request2["servers"])):
            if init == True:
                loadingscreen(totalrequests, i + 3)

            if stopevent.is_set():
                return
            request3, status3 = getapi("https://servers.legacyminecraft.com/api/getPlayersOnline?id=" + str(request2["servers"][i]["id"]))
            request3.update(request2["servers"][i])
            serverlist.append(request3)
        cls()
        serverlist.sort(key = sortbycount, reverse = True)

        print("Total current server count: " + str(request["totalServers"]))
        print("Total of unique user joins: " + str(request["totalUsers"]))
        print("Total users online: " + str(request["totalUsersOnline"]) + "\n")

        if stopevent.is_set():
            break
        for i in range(len(serverlist)):
            print(c.aqua + str(i + 1) + ") " + c.reset + serverlist[i]["name"] + 
            " (" + c.aqua + str(serverlist[i]["count"]) + c.reset + " players online)")

            print("UUID: " + c.aqua + serverlist[i]["uuid"] + c.reset
            + " (ID " + c.aqua + str(serverlist[i]["id"]) + c.reset + ")")

            print("Player list: ", end = "")

            if len(serverlist[i]["players"]) != 0:
                for j in range(len(serverlist[i]["players"])):
                    commaloop(j)
                    print(serverlist[i]["players"][j], end = "")
            else:
                print("No players online :(", end = "")
            
            print("\n")
        print("\nPress " + c.aqua + "ENTER" + c.reset + " to return to previous menu.\n")
        if init == True:
            break


def legacytracker():
    stopevent = threading.Event()
    initthread = threading.Thread(target=ltthread, args=(stopevent,True,))
    initthread.start()
    initthread.join()

    if confvalues["general"]["enableLegacyTrackerAutoRefresh"] == True:
        loopthread = threading.Thread(target=ltthread, args=(stopevent,False,))
        loopthread.start()

    input()
    stopevent.set()

    if confvalues["general"]["enableLegacyTrackerAutoRefresh"] == True:
        loopthread.join()
    
    main()


def asciilogo():
    print("""
                      /88                 /88
                      | 88                | 88
  """ + c.aqua + """/8888888  """ + c.reset + """/8888888 /888888    /888888  /888888   /8888888
 """ + c.aqua + """/88_____/ """ + c.reset + """/88_____/|_  88_/   |____  88|_  88_/  /88_____/
""" + c.aqua + """| 88      """ + c.reset + """|  888888   | 88      /8888888  | 88   |  888888 
""" + c.aqua + """| 88       """ + c.reset + """\\____  88  | 88 /88 /88__  88  | 88 /88\\____  88
""" + c.aqua + """|  8888888 """ + c.reset + """/8888888/  |  8888/|  8888888  |  8888//8888888/
 """ + c.aqua + """\\_______/""" + c.reset + """|_______/    \\___/   \\_______/   \\___/ |_______/ 
""")

def welcometext():
    print("Welcome to " + c.aqua + "cstats " + version + c.reset + "!")
    print("Type the " + c.aqua + "name of a function " + c.reset + "or its " + c.aqua + "numerical ID " + c.reset + "from the list below and press " + c.aqua + "ENTER\n" + c.reset)

def welcomescreen():
    asciilogo()
    randomquote()
    welcometext()

def about():
    print("About " + c.aqua + "cstats " + version + c.reset + ":")

    asciilogo()

    print("Unofficial command line based statistics program for RetroMC and BetaMC")

    print("\nCredits:")
    print(c.aqua + "SvGaming" + c.reset + " - Project lead")
    print(c.aqua + "Noggisoggi" + c.reset + " - Creator of player list script which cstats is based on")
    print(c.aqua + "JohnyMuffin" + c.reset + " - Creator of RetroMC and Legacy Tracker related APIs utilized by cstats")
    print(c.aqua + "zavdav" + c.reset + " - Tester, told me about the getUser API, gave ideas for improving the ping feature, creator of BetaMC APIs used by cstats")
    print(c.aqua + "Pilzhut5" + c.reset + " - Contribution of .deb build scripts, .desktop file, charts, location map, RetroMC countries and other stuff")
    print(c.aqua + "Jaoheah" + c.reset + " - Switched the options around on the menu")

    print("\nGitHub repository: " + c.aqua + "https://github.com/svgaming234/cstats" + c.reset)
    print("Licensed under the MIT license. Read " + c.aqua + "https://github.com/svgaming234/cstats/blob/master/LICENSE" + c.reset + " for more info.")

    entertocontinue()
    main()

def resetcache():
    print("This option resets the UUID-Username cache located at " + c.aqua + confpath + "uuidusernamecache" + c.reset + ". Are you sure you want to reset it?\n")

    print(c.aqua + "1) " + c.reset + "yes")
    print(c.aqua + "0) " + c.reset + "no\n")

    choose = input("> ").lower()

    if choose == "1" or choose == "yes" or choose == "y":
        cache = open(confpath + "uuidusernamecache", "w")
        cache.close()
    elif choose == "0" or choose == "no" or choose == "n" or choose == "exit":
        return
    else:
        cls()
        print(c.red + "Error: Invalid option!" + c.reset)
        resetcache()

def resetconfig():
    print("This option resets the configuration file located at " + c.aqua + confpath + "config.ini" + c.reset + ". Are you sure you want to reset it?")
    print(c.yellow + "NOTE: This option will also restart the program to make sure all changes are applied.\n" + c.reset)

    print(c.aqua + "1) " + c.reset + "yes")
    print(c.aqua + "0) " + c.reset + "no\n")

    choose = input("> ").lower()

    if choose == "1" or choose == "yes" or choose == "y":
        cache = open(confpath + "config.ini", "w")
        cache.close()
        generateallconfigs()
        init()
    elif choose == "0" or choose == "no" or choose == "n" or choose == "exit":
        return
    else:
        cls()
        print(c.red + "Error: Invalid option!" + c.reset)
        resetcache()

def showconfigpath():
    print("Your cstats configuration directory is located at: " + c.aqua + confpath + c.reset)
    print("Additional configuration options can be adjusted in " + c.aqua + "config.ini" + c.reset + " within that folder.\n")

    print("You will be returned to the previous menu if you choose to open the file in a text editor automatically.\n")
    
    cmdline = None
    if confvalues["editor"]["cliConfigEditing"]:
        if confvalues["editor"]["cliEditor"] != "None":
            cmdline = confvalues["editor"]["cliEditor"].split()
        else:
            if platform.system() == "Windows":
                if shutil.which("edit"):
                    cmdline = ["edit"]
                elif shutil.which("notepad"):
                    cmdline = ["notepad"]
            elif platform.system() == "Darwin":
                if shutil.which("nano"):
                    cmdline = ["nano"]
                elif shutil.which("emacs"):
                    cmdline = ["emacs"]
                elif shutil.which("vi"):
                    cmdline = ["vi"]
                elif shutil.which("open"):
                    cmdline = ["open", "-t"]
            else:
                if os.getenv("EDITOR"):
                    cmdline = [os.getenv("EDITOR")]
                else:
                    for editor in (["editor"], ["nano"], ["emacs"], ["nvim"], ["vim"], ["vi"], ["busybox", "vi"], ["ed"]):
                        if shutil.which(editor[0]):
                            cmdline = editor
                            break
                if cmdline == None and shutil.which("xdg-open"):
                    cmdline = ["xdg-open"]
    else:
        if confvalues["editor"]["guiEditor"] != "None":
            cmdline = confvalues["editor"]["guiEditor"].split()
        else:
            if platform.system() == "Windows":
                if shutil.which("notepad"):
                    cmdline = ["notepad"]
            elif platform.system() == "Darwin":
                if shutil.which("open"):
                    cmdline = ["open", "-t"]
            elif shutil.which("xdg-open"):
                cmdline = ["xdg-open"]

    if cmdline != None:
        print(c.aqua + "1) " + c.reset + "open config.ini")
        print(c.aqua + "0) " + c.reset + "exit")

        choice = input("> ").lower()

        if choice == "1" or choice.startswith("open"):
            cmdline.append(Path(confpath) / "config.ini")
            if confvalues["editor"]["cliConfigEditing"]:
                subprocess.run(cmdline)
            else:
                subprocess.Popen(cmdline, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    else:
        entertocontinue()

def options():
    print("Please select an " + c.aqua + "option.\n" + c.reset)

    print(c.aqua + "1) " + c.reset + "resetCache")
    print(c.aqua + "2) " + c.reset + "resetConfig")
    print(c.aqua + "3) " + c.reset + "showConfigPath")
    print(c.aqua + "4) " + c.reset + "updateCache")
    print(c.aqua + "5) " + c.reset + "apiTest")
    print(c.aqua + "0) " + c.reset + "exit\n")

    choose = input("> ").lower()

    if choose == "1" or choose == "resetcache":
        cls()
        resetcache()
        cls()
        options()
    if choose == "2" or choose == "resetconfig":
        cls()
        resetconfig()
        cls()
        options()
    if choose == "3" or choose == "showconfigpath":
        cls()
        showconfigpath()
        cls()
        options()
    if choose == "4" or choose == "updateCache":
        cls()
        updateCache()
        cls()
        options()
    if choose == "5" or choose == "apiTest":
        cls()
        apiTestMode()
        cls()
        options()
    elif choose == "0" or choose == "exit":
        main()
    else:
        cls()
        print(c.red + "Error: Invalid option!" + c.reset)
        options()

def init():
    global c
    generatefilestructure()
    readallconfigs()
    c = colors()

    if confvalues["general"]["changeWindowTitle"] == True:
        setwindowtitle("cstats " + version)
    
    global latestversionstr
    latestversionstr = ""

    if confvalues["general"]["displayColors"] == False:
        # slightly janky way to blank out all color codes
        c.reset = c.red = c.aqua = c.yellow = c.white = ""
        # mc colors
        c.mc0highlight = c.mc0 = c.mc1 = c.mc2 = c.mc3 = c.mc4 = c.mc5 = c.mc6 = c.mc7 = c.mc8 = c.mc9 = c.mca = c.mcb = c.mcc = c.mcd = c.mce = c.mcf = ""

    if confvalues["general"]["checkForUpdates"] == True:
        try:
            request = requests.head("https://github.com/svgaming234/cstats/releases/latest", allow_redirects=True, timeout = 3)
            latestversion = request.url.split("/")[-1]

            if version != latestversion:
                latestversionstr = c.yellow + "A new version is available! Please update to " + latestversion + c.reset
        except requests.exceptions.Timeout:
            latestversionstr = c.red + "Failed to check for updates (timed out)! Please check your internet connection." + c.reset
        except requests.exceptions.ConnectionError:
            latestversionstr = c.red + "Failed to check for updates (connection error)! Please check your internet connection." + c.reset
        except:
            latestversionstr = c.red + "Failed to check for updates (unspecified error)! Please check your internet connection." + c.reset

    main()

def main():
    cls()
    global argused
    global confargused
    while True:
        try:
            argused
            confargused
        except NameError:
            argused = False
            confargused = False

        if len(sys.argv) > 1 and argused == False:
            choose = sys.argv[1]
            argused = True
        elif confvalues["general"]["defaultSubMenu"].lower() != "none" and argused == False and confargused == False:
            choose = confvalues["general"]["defaultSubMenu"]
            confargused = True
        elif argused == True:
            sys.exit(0)
        else:
            print(latestversionstr, end="")

            welcomescreen()

            print(c.aqua + "Main" + c.reset + " menu, select a " + c.aqua + "server" + c.reset + " to view stats specific to it\n")

            print(c.aqua + "1) " + c.reset + "retromc")
            print(c.aqua + "2) " + c.reset + "betamc")
            print(c.aqua + "3) " + c.reset + "serverping")
            print(c.aqua + "4) " + c.reset + "legacytracker")
            print(c.aqua + "8) " + c.reset + "options")
            print(c.aqua + "9) " + c.reset + "about")
            print(c.aqua + "0) " + c.reset + "exit")

            print("\nThis program is still a work in progress, report issues to SvGaming")

            choose = input("> ").lower()

        if choose == "1" or choose == "retromc":
            rmc.menu()
            cls()
        elif choose == "2" or choose == "betamc":
            bmc.menu()
            cls()
        elif choose == "3" or choose == "serverping":
            cls()
            serverping()
        elif choose == "4" or choose == "legacytracker":
            cls()
            legacytracker()
        elif choose == "8" or choose == "options":
            cls()
            options()
        elif choose == "9" or choose == "about":
            cls()
            about()
        elif choose == "0" or choose == "exit":
            if confvalues["general"]["changeWindowTitle"] == True:
                setwindowtitle("")
            sys.exit(0)
        else:
            cls()
            print(c.red + "Error: Invalid option!" + c.reset)

if __name__ == "__main__":
    init()
