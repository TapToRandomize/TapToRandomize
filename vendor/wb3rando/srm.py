import sys
from os import path, remove, mkdir
import shutil
from time import time
from gatelib import *
import binascii

# the same folder where this program is stored
if getattr(sys, 'frozen', False):
        mainFolder = path.dirname(sys.executable) # EXE (executable) file
else:
        mainFolder = path.dirname(path.realpath(__file__)) # PY (source) file
sys.path.append(mainFolder)
outputFolder = path.join(mainFolder, "output")

# GUI imports
try:
        import Tkinter as tk
        from Tkinter.filedialog import askopenfilename
        from Tkinter import font as tkFont
        from Tkinter.messagebox import showinfo, showerror
except ImportError:
        import tkinter as tk
        from tkinter.filedialog import askopenfilename
        from tkinter import font as tkFont
        from tkinter.messagebox import showinfo, showerror
try:
        import ttk
        py3 = False
except ImportError:
        import tkinter.ttk as ttk
        py3 = True

import classes
try:
        from randomizer import *
except:
        tk.Tk().withdraw()
        showerror("Randomizer Not Found", "Valid randomizer file not found. Make sure it is named \"randomizer.py\" and does not contain any errors.")
        sys.exit()

stringLen = 5+ceil(len(Optional_Rulesets)/5.0)

timedOut = False
numAllCombinations = 1
currNumCombinations = 0
currRomIndex = 0
currRulesetPage = 0

def main():
        initRomInfoVars()
        setDefaultRuleNum()
        vp_start_gui()

def initRomInfoVars():
        global Rom_Name, Rom_File_Format, Rom_Hash

        try:
                if not isinstance(Rom_Name, list):
                        Rom_Name = [Rom_Name]
        except:
                Rom_Name = ["ROM"]
        try:
                if not isinstance(Rom_File_Format, list):
                        Rom_File_Format = [Rom_File_Format]
        except:
                Rom_File_Format = [""]
        try:
                if not isinstance(Rom_Hash, list):
                        Rom_Hash = [Rom_Hash]
        except:
                Rom_Hash = [None]
        

# The main randomize function.
def randomize():
        global sourceRoms
        global currSeed, seedString
        global endTime
        global numAllCombinations, currNumCombinations
        global Attributes, originalAttributes

        for sr in sourceRoms:
                if not path.isfile(sr.get()):
                        return (False, "Invalid ROM input.")

        numOfSeeds = int(numSeeds.get())
        numSeedsGenerated = 0
        for seedNum in range(numOfSeeds):
                originalAttributes = copy.copy(Attributes)
                if useSeed.get() == "1":
                        seedString = seedInput.get()
                        try:
                                assert len(seedString) == stringLen
                                assert verifySeed(seedString[:-5], [1]*len(optionalRulesetsList), 36)
                        except:
                                print("Invalid seed.")
                                return (False, "Invalid seed.")
                        decodedSeedVals = decodeSeed(seedString[:-5], [1]*len(optionalRulesetsList), 36)
                        for i in range(len(optionalRulesetsList)):
                                optionalRulesetsList[i] = (optionalRulesetsList[i][0], decodedSeedVals[i])
                        currSeed = int(seedString, 36)
                else:
                        varArray = []
                        maxValueArray = []
                        for ruleset in optionalRulesetsList:
                                varArray.append(ruleset[1])
                                maxValueArray.append(1)
                        settingsSeed = encodeSeed(varArray, maxValueArray, 36)[0]
                        maxVal = int("ZZZZZ", 36)
                        genSeed = random.randint(0, maxVal)
                        currSeed = (settingsSeed*(maxVal+1)) + genSeed
                        seedString = str(dec_to_base(currSeed, 36)).upper().zfill(stringLen)
                myRules = copy.copy(Required_Rules)
                for ruleset in optionalRulesetsList:
                        if ruleset[1] == 1:
                                for rule in getFromListByName(Optional_Rulesets, ruleset[0]).rules:
                                        myRules.append(rule)
                enabledRulesetsByName = [ruleset[0] for ruleset in optionalRulesetsList if ruleset[1] == 1]
                for att in Attributes:
                        lockFlag = False
                        for rulesetGroup in att.lock_if_enabled:
                                if arrayOverlap(rulesetGroup, enabledRulesetsByName) == len(rulesetGroup):
                                        lockFlag = True
                                        break
                        if not lockFlag:
                                if len(att.lock_unless_enabled) > 0:
                                        lockFlag = True
                                        for rulesetGroup in att.lock_unless_enabled:
                                                if arrayOverlap(rulesetGroup, enabledRulesetsByName) == len(rulesetGroup):
                                                        lockFlag = False
                                                        break
                        if lockFlag:
                                with open(sourceRoms[att.addresses[0][1] - 1].get(), "rb") as tempFile:
                                        tempFile.seek(att.addresses[0][0])
                                        defaultValue = 0
                                        for i in range(att.number_of_bytes):
                                                defaultValue += (tempFile.read(1) or b"\x00")[0] * (256**i) # little endian by default
                                        if not att.is_little_endian:
                                                defaultValue = swapEndianness(defaultValue, att.number_of_bytes)
                                if not (defaultValue in att.possible_values):
                                        att.possible_values.append(defaultValue)
                                myRules.append(Rule(
                                        description="Lock: "+att.name,
                                        left_side=value(att.name),
                                        rule_type="==",
                                        right_side=defaultValue
                                        ))
                startTime = time()
                endTime = startTime + Timeout
                random.seed(currSeed)
                random.shuffle(Attributes)
                simplifiedRules = []
                for rule in myRules:
                        rule.simplifyRule(simplifiedRules)
                myRules = simplifiedRules
                myRules.sort(key=getNumCombinations)
                setNumAllCombinations()
                try:
                        result = optimizeAttributes(myRules)
                except:
                        errorMessage = "At least one of your rules is bad (has no possible solution)."
                        print(errorMessage)
                        resetAttributesAndSeed()
                        return (False, errorMessage)
                if not result:
                        errorMessage = "The program timed out (seed generation took longer than "+str(Timeout)+" seconds)."
                        # \n\nEstimated time for current combination of rules: unknown."
                        print(errorMessage)
                        resetAttributesAndSeed()
                        return (False, errorMessage)
                # initialize Attributes
                shuffleAllAttributes()
                for rule in myRules:
                        rule.relatedAttributes.sort(key=getShuffledAttributeNum)
                '''
                print("Generating values...")
                if not (shotgunApproach(myRules)
                        or ((not Slow_Mode) and enforceRulesetBacktracking(myRules))
                        or (Slow_Mode and enforceRulesetBruteForce(myRules))):
                        errorMessage = ""
                        if timedOut:
                                errorMessage = "The program timed out (seed generation took longer than "+str(Timeout)+" seconds)."
                                # The next line only works for brute force, not backtracking
                                # \n\nEstimated time for current combination of rules given your computer's speed: up to "+str(round(numAllCombinations*Timeout/currNumCombinations, 1))+" seconds."
                        elif useSeed.get() == "1":
                                errorMessage = "Invalid seed."
                        else:
                                errorMessage = "No combination of values satisfies the given combination of rules. Maybe it's just a bad seed?"
                        print(errorMessage)
                        resetAttributesAndSeed()
                        return (False, errorMessage)
                '''
                generatedRom = generateRom()
                resetAttributesAndSeed()                                  
                if generateLog.get() == "1":
                        generateTextLog()
                for att in Attributes:
                        att.resetToDefault()
                if generatedRom[0]:
                        numSeedsGenerated += 1
                else:
                        return generatedRom
        resetAttributesAndSeed()
        return (True, "Successfully generated "+str(numSeedsGenerated)+" seed"+("s." if numSeedsGenerated != 1 else "."))

# Optimize attributes by checking each rule and attempting to remove any values that are guaranteed to fail.
# For example, if the rule "value("A")>=5" is enabled, this will remove any value of "A"<5.
def optimizeAttributes(ruleset):
        global endTime, timedOut

        setNumAllCombinations()
        for rule in ruleset:
                numRuleCombinations = getNumCombinations(rule)
                # only optimize an attribute if it would take a negligible amount of time
                if numRuleCombinations < 150000: # 150,000 combinations is what my 3.5 year old laptop checks in about half a second
                        newPossibleValues = []
                        for i in range(len(rule.relatedAttributes)):
                                rule.relatedAttributes[i].resetToFirstValue()
                                newPossibleValues.append([False] * len(rule.relatedAttributes[i].possible_values))
                        nextValueSet = True
                        while nextValueSet:
                                if Timeout > 0 and time() > endTime:
                                        timedOut = True
                                        return False
                                if rule.rulePasses(): # you could also check if all current values are True, then skip the rule check (but I think this would be less efficient)
                                        for i in range(len(rule.relatedAttributes)):
                                                newPossibleValues[i][rule.relatedAttributes[i].index] = True
                                nextValueSet = False
                                for i in range(len(rule.relatedAttributes)):
                                        if rule.relatedAttributes[i].setToNextValue():
                                                nextValueSet = True
                                                break
                        for i in range(len(rule.relatedAttributes)):
                                newVals = []
                                for j in range(len(rule.relatedAttributes[i].possible_values)):
                                        if newPossibleValues[i][j] == True:
                                                newVals.append(rule.relatedAttributes[i].possible_values[j])
                                rule.relatedAttributes[i].possible_values = newVals
                                rule.relatedAttributes[i].resetToFirstValue()
        numAllCombinationsNew = 1
        for att in Attributes:
                numAllCombinationsNew *= len(att.possible_values)
        try:
                print(str(round((1-(numAllCombinationsNew/numAllCombinations))*100, 3))+"% reduction in seed generation time.")
        except:
                print("Something broke. Close the program, reopen, and try again.") # This shouldn't happen
                return False
        return True

# Attempt 50 completely random combinations before attempting a normal approach.
# This is useful for overcoming unlucky RNG without negatively affecting anything else.
def shotgunApproach(ruleset):
        ruleNum = 0
        numAttempts = 0

        while ruleNum < len(ruleset):
                if not ruleset[ruleNum].rulePasses():
                        shuffleAllAttributes()
                        numAttempts += 1
                        if numAttempts >= 50:
                                return False
                        ruleNum = 0
                else:
                        ruleNum += 1
        return True

# Backtracking constraint satisfaction across related Attributes only.
def enforceRulesetBacktracking(ruleset):
        global endTime, timedOut
        global currNumCombinations

        ruleNum = 0
        currNumCombinations = 0

        while ruleNum < len(ruleset):
                passedCurrRuleBatch = True
                for nestedRuleNum in range(ruleNum+1):
                        if not ruleset[nestedRuleNum].rulePasses():
                                passedCurrRuleBatch = False
                                break
                if not passedCurrRuleBatch:
                        currNumRelated = len(ruleset[ruleNum].relatedAttributes) - 1
                        while not ruleset[ruleNum].relatedAttributes[currNumRelated].setToNextValue():
                                currNumRelated -= 1
                                if currNumRelated < -100:
                                        return False
                else:
                        ruleNum += 1
                currNumCombinations += 1
                print (currNumCombinations)
        return True

# Brute force constraint satisfaction across all Attributes.
# May work marginally better than backtracking in rare situations (at best),
# but is significantly slower to the point of sometimes being impractical.
def enforceRulesetBruteForce(ruleset):
        global endTime
        global timedOut
        global currNumCombinations

        ruleNum = 0
        currNumCombinations = 0

        while ruleNum < len(ruleset):
                if not ruleset[ruleNum].rulePasses():
                        if Timeout > 0 and time() > endTime:
                                timedOut = True
                                return False
                        nextValueSet = False
                        for att in Attributes:
                                if att.setToNextValue():
                                        nextValueSet = True
                                        break
                        if not nextValueSet:
                                return False
                        ruleNum = 0
                        currNumCombinations += 1
                else:
                        ruleNum += 1
        return True

# Generate a ROM using the determined Attribute values.
def generateRom():
        global sourceRoms
        global seedString

        allNewRoms = []
        success = True
        for i in range(len(sourceRoms)):
                romName, romExt = path.splitext(path.basename(sourceRoms[i].get()))
                newRom = path.join(outputFolder, romName+"-"+seedString+romExt)
                allNewRoms.append(newRom)
                if not path.isdir(outputFolder):
                        mkdir(outputFolder)
                shutil.copyfile(sourceRoms[i].get(), newRom)
                try:
                        file = open(newRom, "r+b")

                        ### SETTINGS ###

                        for att in Attributes:
                                if att.name == "Entrance_Randomizer":
                                        if att.value == 0:
                                                Entrance_Randomizer = 0
                                        else:
                                                Entrance_Randomizer = 1
                                if att.name == "Heart_Randomizer":
                                        if att.value == 0:
                                                Initial_Hearts_Randomizer = 0
                                        else:
                                                Initial_Hearts_Randomizer = 1        
                                if att.name == "Initial_Equip_Randomizer":
                                        if att.value == 0:
                                                Initial_Equipment_Randomizer = 0
                                        else:
                                                Initial_Equipment_Randomizer = 1        
                                if att.name == "At_Least_One_Heart":
                                        if att.value == 0:
                                                Force_First_Heart = 0
                                        else:
                                                Force_First_Heart = 1
                                if att.name == "Easy_BioMeka":
                                        if att.value == 0:
                                                BioMeka = 0
                                        else:
                                                BioMeka = 1
                                



                        Platforms = ["Left","Left","Left","Left","Right","Right","Right","Right","End"]
                        Random_Platform = random.choice(Platforms)


                        if Random_Platform == "Left":
                                for att in Attributes:
                                        if att.name == "Begin_Platforms1":
                                                att.value = 3
                                        if att.name == "Begin_Platforms2":
                                                att.value = 2
                        elif Random_Platform == "Right":
                                for att in Attributes:                                
                                        if att.name == "Begin_Platforms1":
                                                att.value = 3
                                        if att.name == "Begin_Platforms2":
                                                att.value = 100
                        elif Random_Platform == "End":
                                for att in Attributes:
                                        if att.name == "Begin_Platforms1":
                                                att.value = 3
                                        if att.name == "Begin_Platforms2":
                                                att.value = 8
                        else:
                                print("ERROR")

                        

                        Exits = ["Start","Alsedo_Inn","Pura_Inn","Begonia_Inn","Childam_Inn","Lilly_Inn",
                                 "Alsedo_Tele_Bot","Alsedo_Tele_Top",
                                 "Pura_Castle_Out","Pura_Castle_In","Sewers_Start_Out","Sewers_Start_In",
                                 "Cave_to_Myc","Exit_Myc_Left","Exit_Myc_Right","Alsedo_Forest",
                                 "Sewers_Waterfall","Tower_Bot","Tower_Top_Outside","Tower_Top_Inside",
                                 "Tower_Mid_Inside","Pura_To_Tower","Lilly_From_Pura","Lilly_To_Pura_Inside",
                                 "Pura_To_Lilly_Inside","Pura_From_Lilly","Exit_Temple","Enter_Temple",
                                 "Begonia_Elder_Out","Begonia_Elder_In","Begonia_Pura_Out","Begonia_Pura_In",
                                 "Pura_Begonia_Out","Pura_Begonia_In","Pura_Childam_Out","Pura_Childam_In",
                                 "Chil_Pura_In","Chil_Pura_Out","To_Sphinx","From_StarKey",
                                 "Volcano_In","Volcano_Out","Volcano_Secret_Heart","Volcano_From_Secret_Heart",
                                 "Demo"                                 
                                 ]

                        Entrances = ["Alsedo","Pura","Begonia","Childam","Lilly",
                                     "To_Alsedo_Forest",
                                     "To_Sphinx","From_StarKey",
                                     "From_Volcano","Well_Door"]

                        ### Randomize the Demo ###
                        
                        Random_Exit = random.choice(Exits)
                        if Random_Exit == "Start":
                                Value_1 = 1
                                Value_2 = 20
                        elif Random_Exit == "Alsedo_Inn":
                                Value_1 = 3
                                Value_2 = 32
                        elif Random_Exit == "Pura_Inn":
                                Value_1 = 3
                                Value_2 = 40
                        elif Random_Exit == "Begonia_Inn":
                                Value_1 = 3
                                Value_2 = 68
                        elif Random_Exit == "Childam_Inn":
                                Value_1 = 1
                                Value_2 = 218
                        elif Random_Exit == "Lilly_Inn":
                                Value_1 = 3
                                Value_2 = 48
                        elif Random_Exit == "Pura_Castle_Out":
                                Value_1 = 1
                                Value_2 = 28
                        elif Random_Exit == "Pura_Castle_In":
                                Value_1 = 1
                                Value_2 = 150
                        elif Random_Exit == "Alsedo_Tele_Bot":
                                Value_1 = 1
                                Value_2 = 34
                        elif Random_Exit == "Alsedo_Tele_Top":
                                Value_1 = 1
                                Value_2 = 40
                                
                        elif Random_Exit == "Sewers_Start_Out":
                                Value_1 = 1
                                Value_2 = 46
                        elif Random_Exit == "Sewers_Start_In":
                                Value_1 = 1
                                Value_2 = 64
                        elif Random_Exit == "Cave_to_Myc":
                                Value_1 = 1
                                Value_2 = 70
                        elif Random_Exit == "Myconid":
                                Value_1 = 1
                                Value_2 = 76
                        elif Random_Exit == "Exit_Myc_Left":
                                Value_1 = 1
                                Value_2 = 88
                        elif Random_Exit == "Exit_Myc_Right":
                                Value_1 = 1
                                Value_2 = 82
                        elif Random_Exit == "Alsedo_Forest":
                                Value_1 = 1
                                Value_2 = 94
                        elif Random_Exit == "Sewers_Waterfall":
                                Value_1 = 1
                                Value_2 = 100
                        elif Random_Exit == "Tower_Bot":
                                Value_1 = 1
                                Value_2 = 112
                        elif Random_Exit == "Tower_Top_Outside":
                                Value_1 = 1
                                Value_2 = 106
                                
                        elif Random_Exit == "Tower_Top_Inside":
                                Value_1 = 1
                                Value_2 = 124
                        elif Random_Exit == "Tower_Mid_Inside":
                                Value_1 = 1
                                Value_2 = 118
                        elif Random_Exit == "Pura_To_Tower":
                                Value_1 = 1
                                Value_2 = 144
                        elif Random_Exit == "Lilly_From_Pura":
                                Value_1 = 1
                                Value_2 = 164
                        elif Random_Exit == "Lilly_To_Pura_Inside":
                                Value_1 = 1
                                Value_2 = 176
                        elif Random_Exit == "Pura_To_Lilly_Inside":
                                Value_1 = 1
                                Value_2 = 182
                        elif Random_Exit == "Pura_From_Lilly":
                                Value_1 = 1
                                Value_2 = 130
                        elif Random_Exit == "Exit_Temple":
                                Value_1 = 1
                                Value_2 = 170
                        elif Random_Exit == "Enter_Temple":
                                Value_1 = 1
                                Value_2 = 188
                        elif Random_Exit == "Begonia_Elder_Out":
                                Value_1 = 2
                                Value_2 = 66
                                
                        elif Random_Exit == "Begonia_Elder_In":
                                Value_1 = 2
                                Value_2 = 72
                        elif Random_Exit == "Begonia_Pura_Out":
                                Value_1 = 2
                                Value_2 = 78
                        elif Random_Exit == "Begonia_Pura_In":
                                Value_1 = 2
                                Value_2 = 84
                        elif Random_Exit == "Pura_Begonia_Out":
                                Value_1 = 2
                                Value_2 = 90
                        elif Random_Exit == "Pura_Begonia_In":
                                Value_1 = 1
                                Value_2 = 156
                        elif Random_Exit == "Pura_Childam_Out":
                                Value_1 = 2
                                Value_2 = 96
                        elif Random_Exit == "Pura_Childam_In":
                                Value_1 = 2
                                Value_2 = 102
                        elif Random_Exit == "Chil_Pura_In":
                                Value_1 = 2
                                Value_2 = 108
                        elif Random_Exit == "Chil_Pura_Out":
                                Value_1 = 1
                                Value_2 = 136
                        elif Random_Exit == "To_Sphinx":
                                Value_1 = 2
                                Value_2 = 60
                                
                        elif Random_Exit == "From_StarKey":
                                Value_1 = 4
                                Value_2 = 10
                        elif Random_Exit == "Volcano_Out":
                                Value_1 = 2
                                Value_2 = 234
                        elif Random_Exit == "Volcano_In":
                                Value_1 = 2
                                Value_2 = 240
                        elif Random_Exit == "Volcano_Secret_Heart":
                                Value_1 = 2
                                Value_2 = 36
                        elif Random_Exit == "Volcano_From_Secret_Heart":
                                Value_1 = 2
                                Value_2 = 252
                        elif Random_Exit == "Demo":
                                Value_1 = 3
                                Value_2 = 76

                        else:
                                print("ERROR!")
                                print(Random_Exit)                                        

                        for att in Attributes:
                                if att.name == "Demo1":
                                        att.value = Value_1
                                if att.name == "Demo2":
                                        att.value = Value_2

                        ### Random Start ###
                                        
                        Ok_Start_Exit = ["Start","Alsedo_Inn","Pura_Inn","Lilly_Inn", "Alsedo_Tele_Bot","Alsedo_Tele_Top",
                                 "Pura_Castle_Out","Pura_Castle_In","Sewers_Start_Out","Sewers_Start_In",
                                 "Alsedo_Forest","Sewers_Waterfall","Tower_Bot","Tower_Top_Outside","Tower_Top_Inside",
                                 "Tower_Mid_Inside","Pura_To_Tower","Lilly_From_Pura","Lilly_To_Pura_Inside",
                                 "Pura_To_Lilly_Inside","Pura_From_Lilly","Exit_Temple","Enter_Temple",
                                 "Demo"                                 
                                 ]

                        Start_Location = ""
                        
                        Random_Exit = random.choice(Ok_Start_Exit)
                        if Random_Exit == "Start":
                                Value_1 = 1
                                Value_2 = 20
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Alsedo_Inn":
                                Value_1 = 3
                                Value_2 = 32
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Pura_Inn":
                                Value_1 = 3
                                Value_2 = 40
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Lilly_Inn":
                                Value_1 = 3
                                Value_2 = 48
                                Start_Location = "Left_Swamp"
                        elif Random_Exit == "Pura_Castle_Out":
                                Value_1 = 1
                                Value_2 = 28
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Pura_Castle_In":
                                Value_1 = 1
                                Value_2 = 150
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Alsedo_Tele_Bot":
                                Value_1 = 1
                                Value_2 = 34
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Alsedo_Tele_Top":
                                Value_1 = 1
                                Value_2 = 40
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Sewers_Start_Out":
                                Value_1 = 1
                                Value_2 = 46
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Sewers_Start_In":
                                Value_1 = 1
                                Value_2 = 64
                                Start_Location = "Right_Swamp"
                                
                        elif Random_Exit == "Alsedo_Forest":
                                Value_1 = 1
                                Value_2 = 94
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Sewers_Waterfall":
                                Value_1 = 1
                                Value_2 = 100
                                Start_Location = "Right_Swamp"
                                Detailed_Start_Location = "Puraprill"
                        elif Random_Exit == "Tower_Bot":
                                Value_1 = 1
                                Value_2 = 112
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Tower_Top_Outside":
                                Value_1 = 1
                                Value_2 = 106
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Tower_Top_Inside":
                                Value_1 = 1
                                Value_2 = 124
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Tower_Mid_Inside":
                                Value_1 = 1
                                Value_2 = 118
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Pura_To_Tower":
                                Value_1 = 1
                                Value_2 = 144
                                Start_Location = "Right_Swamp"
                        elif Random_Exit == "Lilly_From_Pura":
                                Value_1 = 1
                                Value_2 = 164
                                Start_Location = "Left_Swamp"
                        elif Random_Exit == "Lilly_To_Pura_Inside":
                                Value_1 = 1
                                Value_2 = 176
                                Start_Location = "Either_Swamp"
                        elif Random_Exit == "Pura_To_Lilly_Inside":
                                Value_1 = 1
                                Value_2 = 182
                                Start_Location = "Either_Swamp"
                                
                        elif Random_Exit == "Pura_From_Lilly":
                                Value_1 = 1
                                Value_2 = 130
                                Start_Location = "Right_Swamp"
                                Detailed_Start_Location = "Puraprill"
                        elif Random_Exit == "Exit_Temple":
                                Value_1 = 1
                                Value_2 = 170
                                Start_Location = "Left_Swamp"
                        elif Random_Exit == "Enter_Temple":
                                Value_1 = 1
                                Value_2 = 188
                                Start_Location = "Left_Swamp"
                        elif Random_Exit == "Demo":
                                Value_1 = 3
                                Value_2 = 76
                                Start_Location = "Right_Swamp"

                        else:
                                print("ERROR!")
                                print(Random_Exit)                                        

                        for att in Attributes:
                                if att.name == "Start_Game1":
                                        att.value = Value_1
                                if att.name == "Start_Game2":
                                        att.value = Value_2                        

                        if Entrance_Randomizer > 0:
                                while len(Entrances) > 0:
                                        Random_Entrance = random.choice(Entrances)                                                
                                                
                                        if "To_Sphinx" in Exits:
                                                Random_Exit = "To_Sphinx"
                                                while Random_Entrance in ["From_StarKey","Demo","Start"]:
                                                        Random_Entrance = random.choice(Entrances)        
                                        else:
                                                Random_Exit = random.choice(Exits)

                                        

                                        if Random_Entrance == "Start":
                                                Name_1 = "Start_Game1"
                                                Name_2 = "Start_Game2"
                                                while Random_Exit == "Cave_to_Myc":
                                                        Random_Exit = random.choice(Exits)        
                                        elif Random_Entrance == "Alsedo":
                                                Name_1 = "Alsedo_Inn1"
                                                Name_2 = "Alsedo_Inn2"
                                        elif Random_Entrance == "Pura":
                                                Name_1 = "Pura_Inn1"
                                                Name_2 = "Pura_Inn2"
                                        elif Random_Entrance == "Begonia":
                                                Name_1 = "Begonia_Inn1"
                                                Name_2 = "Begonia_Inn2"
                                        elif Random_Entrance == "Childam":
                                                Name_1 = "Childam_Inn1"
                                                Name_2 = "Childam_Inn2"
                                        elif Random_Entrance == "Lilly":
                                                Name_1 = "Lilly_Inn1"
                                                Name_2 = "Lilly_Inn2"
                                        elif Random_Entrance == "To_Alsedo_Forest":
                                                Name_1 = "To_Alsedo_Forest1"
                                                Name_2 = "To_Alsedo_Forest2"
                                        elif Random_Entrance == "To_Sphinx":
                                                Name_1 = "To_Sphinx1"
                                                Name_2 = "To_Sphinx2"
                                        elif Random_Entrance == "From_StarKey":
                                                Name_1 = "From_StarKey1"
                                                Name_2 = "From_StarKey2"
                                        elif Random_Entrance == "From_Volcano":
                                                Name_1 = "Volcano_Secret_Door1"
                                                Name_2 = "Volcano_Secret_Door2"
                                                
                                        elif Random_Entrance == "Well_Door":
                                                Name_1 = "WellDoor_1"
                                                Name_2 = "WellDoor_2"
                                        elif Random_Entrance == "Demo":
                                                Name_1 = "Demo1"
                                                Name_2 = "Demo2"
                                                
                                        else:
                                                print("ERROR!")


                                        if Random_Exit == "Start":
                                                Value_1 = 1
                                                Value_2 = 20
                                        elif Random_Exit == "Alsedo_Inn":
                                                Value_1 = 3
                                                Value_2 = 32
                                        elif Random_Exit == "Pura_Inn":
                                                Value_1 = 3
                                                Value_2 = 40
                                        elif Random_Exit == "Begonia_Inn":
                                                Value_1 = 3
                                                Value_2 = 68
                                        elif Random_Exit == "Childam_Inn":
                                                Value_1 = 1
                                                Value_2 = 218
                                        elif Random_Exit == "Lilly_Inn":
                                                Value_1 = 3
                                                Value_2 = 48
                                        elif Random_Exit == "Pura_Castle_Out":
                                                Value_1 = 1
                                                Value_2 = 28
                                        elif Random_Exit == "Pura_Castle_In":
                                                Value_1 = 1
                                                Value_2 = 150
                                        elif Random_Exit == "Alsedo_Tele_Bot":
                                                Value_1 = 1
                                                Value_2 = 34
                                        elif Random_Exit == "Alsedo_Tele_Top":
                                                Value_1 = 1
                                                Value_2 = 40
                                                
                                        elif Random_Exit == "Sewers_Start_Out":
                                                Value_1 = 1
                                                Value_2 = 46
                                        elif Random_Exit == "Sewers_Start_In":
                                                Value_1 = 1
                                                Value_2 = 64
                                        elif Random_Exit == "Cave_to_Myc":
                                                Value_1 = 1
                                                Value_2 = 70
                                        elif Random_Exit == "Myconid":
                                                Value_1 = 1
                                                Value_2 = 76
                                        elif Random_Exit == "Exit_Myc_Left":
                                                Value_1 = 1
                                                Value_2 = 88
                                        elif Random_Exit == "Exit_Myc_Right":
                                                Value_1 = 1
                                                Value_2 = 82
                                        elif Random_Exit == "Alsedo_Forest":
                                                Value_1 = 1
                                                Value_2 = 94
                                        elif Random_Exit == "Sewers_Waterfall":
                                                Value_1 = 1
                                                Value_2 = 100
                                        elif Random_Exit == "Tower_Bot":
                                                Value_1 = 1
                                                Value_2 = 112
                                        elif Random_Exit == "Tower_Top_Outside":
                                                Value_1 = 1
                                                Value_2 = 106
                                                
                                        elif Random_Exit == "Tower_Top_Inside":
                                                Value_1 = 1
                                                Value_2 = 124
                                        elif Random_Exit == "Tower_Mid_Inside":
                                                Value_1 = 1
                                                Value_2 = 118
                                        elif Random_Exit == "Pura_To_Tower":
                                                Value_1 = 1
                                                Value_2 = 144
                                        elif Random_Exit == "Lilly_From_Pura":
                                                Value_1 = 1
                                                Value_2 = 164
                                        elif Random_Exit == "Lilly_To_Pura_Inside":
                                                Value_1 = 1
                                                Value_2 = 176
                                        elif Random_Exit == "Pura_To_Lilly_Inside":
                                                Value_1 = 1
                                                Value_2 = 182
                                        elif Random_Exit == "Pura_From_Lilly":
                                                Value_1 = 1
                                                Value_2 = 130
                                        elif Random_Exit == "Exit_Temple":
                                                Value_1 = 1
                                                Value_2 = 170
                                        elif Random_Exit == "Enter_Temple":
                                                Value_1 = 1
                                                Value_2 = 188
                                        elif Random_Exit == "Begonia_Elder_Out":
                                                Value_1 = 2
                                                Value_2 = 66
                                                
                                        elif Random_Exit == "Begonia_Elder_In":
                                                Value_1 = 2
                                                Value_2 = 72
                                        elif Random_Exit == "Begonia_Pura_Out":
                                                Value_1 = 2
                                                Value_2 = 78
                                        elif Random_Exit == "Begonia_Pura_In":
                                                Value_1 = 2
                                                Value_2 = 84
                                        elif Random_Exit == "Pura_Begonia_Out":
                                                Value_1 = 2
                                                Value_2 = 90
                                        elif Random_Exit == "Pura_Begonia_In":
                                                Value_1 = 1
                                                Value_2 = 156
                                        elif Random_Exit == "Pura_Childam_Out":
                                                Value_1 = 2
                                                Value_2 = 96
                                        elif Random_Exit == "Pura_Childam_In":
                                                Value_1 = 2
                                                Value_2 = 102
                                        elif Random_Exit == "Chil_Pura_In":
                                                Value_1 = 2
                                                Value_2 = 108
                                        elif Random_Exit == "Chil_Pura_Out":
                                                Value_1 = 1
                                                Value_2 = 136
                                        elif Random_Exit == "To_Sphinx":
                                                Value_1 = 2
                                                Value_2 = 60
                                                
                                        elif Random_Exit == "From_StarKey":
                                                Value_1 = 4
                                                Value_2 = 10
                                        elif Random_Exit == "Volcano_Out":
                                                Value_1 = 2
                                                Value_2 = 234
                                        elif Random_Exit == "Volcano_In":
                                                Value_1 = 2
                                                Value_2 = 240
                                        elif Random_Exit == "Volcano_Secret_Heart":
                                                Value_1 = 2
                                                Value_2 = 36
                                        elif Random_Exit == "Volcano_From_Secret_Heart":
                                                Value_1 = 2
                                                Value_2 = 252
                                        elif Random_Exit == "Demo":
                                                Value_1 = 3
                                                Value_2 = 76



                                        else:
                                                print("ERROR!")
                                                print(Random_Exit)                                        

                                        for att in Attributes:
                                                if att.name == Name_1:
                                                        att.value = Value_1
                                                if att.name == Name_2:
                                                        att.value = Value_2

                                        Exits.remove(Random_Exit)
                                        Entrances.remove(Random_Entrance)

                        ### Edit Final Boss ###

                        if BioMeka == 1:
                                for att in Attributes:
                                        

                                        if att.name == "Boss_Mode_7":
                                                att.value = 66
                                        if att.name == "Boss_Mode_8":
                                                att.value = 184
                                        if att.name == "Boss_Mode_9":
                                                att.value = 158
                                        if att.name == "Boss_Mode_10":
                                                att.value = 218
                                        if att.name == "Boss_Mode_11":
                                                att.value = 78
                                        if att.name == "Boss_Mode_12":
                                                att.value = 117
                                                
                                        if att.name == "Boss_Mode_13":
                                                att.value = 49
                                        if att.name == "Boss_Mode_14":
                                                att.value = 124
                                        if att.name == "Boss_Mode_15":
                                                att.value = 19
                                        if att.name == "Boss_Mode_16":
                                                att.value = 0
                                        if att.name == "Boss_Mode_17":
                                                att.value = 200
                                        if att.name == "Boss_Mode_18":
                                                att.value = 0
                                        if att.name == "Boss_Mode_19":
                                                att.value = 49
                                        if att.name == "Boss_Mode_20":
                                                att.value = 124
                                        if att.name == "Boss_Mode_21":
                                                att.value = 0
                                        if att.name == "Boss_Mode_22":
                                                att.value = 0
                                        if att.name == "Boss_Mode_23":
                                                att.value = 202
                                        if att.name == "Boss_Mode_24":
                                                att.value = 0
                                        if att.name == "Boss_Mode_25":
                                                att.value = 78
                                        if att.name == "Boss_Mode_26":
                                                att.value = 117
                                        if att.name == "Boss_Mode_27":
                                                att.value = 78
                                        if att.name == "Boss_Mode_28":
                                                att.value = 113
                                                



                        ### CURRENT COUNT = 111 ###

                        
                        All_Checks = [

                              "Init_Weapon","Init_Boots","Init_Armor","Init_Heart1","Init_Heart2","Init_Heart3",

                              "elder_elixer","elder_firestorm","leather_boots","small_spear","chain_mail","wood_shield","medicine","Ocarina_Reward",
                              
                              "Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5",

                              "Heart_Chest","Hard_Armor","Knight_Sword","excalibur","steel_shield",
                              
                              "Charmstone_Purchase","Potion","Ladder_Boots","Marine_Boots","Shield_Magic_Shop","Steel_Armor","Shell_Shield","bat_reward","Elixer_Chests",

                              "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6",

                              "Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money",

                              "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Hint_Lady","Big_Fish_1",

                              "Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return",

                              "Full_Health_1","Quake","Battle_Spear","Ceramic_Boots","Knight_Armor","Knight_Shield","Holy_Water",

                              "Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1","Old_Axe",

                              "Shield_Magic_Chest","Sun_Key","Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid","Big_Mummy_1",

                              "Pygmy_Shield","Power","Flame_Shield","Flame_Armor","Hi_Potion","Elixer_Shop","Fire_Urn","Legend_Sword","Charm_Guy_1","Charm_Guy_2",

                              "Charm_Guy_3","Charm_Guy_4","Charm_Guy_5","Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4","Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7",                                
                                                                
                              "Pyramid_Item_8","Charmstone_Chest","Legend_Boots","Legend_Shield","Legend_Armor","Bracelet_Item","Sphinx_Bonus_Item"
                                      ]
                        
                        All_Items = [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31, ## 32 Equipment ##

                                     32,32,32, 33,33,33 ,34,34,34, 35,35,35, 36,37, ## 14 Spells ##

                                     41,41,41,41,41, 42,42,42,42, 43,44,45,46, ## 5 Charms, 4 Elixers, 4 Health = 13 ##

                                     40,49,50,51,52, 53,54,55,56,57, 58, ## 11 Progression Items ###

                                     64,64,64,64,64, 64,64,64,64,64, 64,64,64,64,64,  ## 15 Hearts ##

                                     128,130,132, 134,136,138, 140,142,144, 146,148,150, 152,154,156, ### 15 Money, Health, Magic Refills ###

                                     146,146,146,148,148,148,150,150,150,150, ### 10 Extra Money ###
                                     
                                     59 ### Rapid Pad -- Secret Item! What does it do if you get it to start!? ###

                                     ]
                        
                        print(len(All_Checks))
                        print(len(All_Items))

                        Starting_Items = ["Init_Heart1","Init_Heart2","Init_Heart3"]

                        Starting_Money = 0

                        Possible_Starter_Items = [2,3,6,
                                                  9,10,11,12,13,14,
                                                  17,18,19,20,21,22,
                                                  28,29,30,
                                                  32,32,32,33,33,33,34,34,34,35,35,36,
                                                  41,41,41,41,41,
                                                  64,64,64,64,64, 64,64,64,64,64, 64,64,64,64,
                                                  128,130,132, 134,136,138, 140,142,144, 146,148,150, 
                                                  146,146,146,148,148,148,150,150,150,150,
                                                  59
                                                  ]

                        
                        Problem_Items = [64,64,64,64,64, 64,64,64,64,64, 64,64,64,64,                                         
                                         128,130,132, 134,136,138, 140,142,144, 146,148,150, 152,154,156,
                                         146,146,146,148,148,148,150,150,150,150]

                        Leather_Boots_Type = ""
                        
                        for att in Attributes:
                                if att.name == "Init_Boots":
                                        if Initial_Equipment_Randomizer == 0:
                                                Random_Boots = 30
                                        else:
                                                Random_Boots = random.choice([28,29,30])
                                        
                                        if Random_Boots == 28:                                               
                                                att.value = 16
                                                Leather_Boots_Type = "Good"
                                        if Random_Boots == 29:                                               
                                                att.value = 32
                                                Leather_Boots_Type = "Good"
                                        if Random_Boots == 30:                                               
                                                att.value = 64
                                                Leather_Boots_Type = "Bad"

                                        All_Items.remove(Random_Boots)
                                        Possible_Starter_Items.remove(Random_Boots)
                                        All_Checks.remove("Init_Boots")
                                                                
                                                
                                if att.name == "Init_Armor":

                                        if Initial_Equipment_Randomizer == 0:
                                                Random_Armor = 14
                                        else:
                                                Random_Armor = random.choice([9,10,11,12,13,14])

                                        
                                        if Random_Armor == 9:                                               
                                                att.value = 2
                                        if Random_Armor == 10:                                               
                                                att.value = 4
                                        if Random_Armor == 11:                                               
                                                att.value = 8
                                        if Random_Armor == 12:                                               
                                                att.value = 16
                                        if Random_Armor == 13:                                               
                                                att.value = 32
                                        if Random_Armor == 14:                                               
                                                att.value = 64


                                        All_Items.remove(Random_Armor)
                                        Possible_Starter_Items.remove(Random_Armor)
                                        All_Checks.remove("Init_Armor")
                                                
                                if att.name == "Init_Weapon":

                                       if Initial_Equipment_Randomizer == 0:
                                               Random_Weapon = 3
                                       else:
                                               Random_Weapon = random.choice([2,3,6])
                                                
                                       if Random_Weapon == 1:                                               
                                               att.value = 2
                                       if Random_Weapon == 2:                                               
                                               att.value = 4
                                       if Random_Weapon == 3:                                               
                                               att.value = 8
                                       if Random_Weapon == 4:                                               
                                               att.value = 16
                                       if Random_Weapon == 6:                                               
                                               att.value = 64

                                       All_Items.remove(Random_Weapon)
                                       Possible_Starter_Items.remove(Random_Weapon)                                       
                                       All_Checks.remove("Init_Weapon")

                        Num_Hearts = 0 

                        Progression_Items = [37,40,
                                             7,15,23,31,
                                             5,25,26,27,41,41,
                                             49,50,
                                             51,52,53,
                                             54,55,56,
                                             57,58,
                                             1,4
                                             ]
                        while len(Starting_Items) > 0:
                                
                                Starter = random.choice(Starting_Items)
                                if Initial_Hearts_Randomizer == 0:
                                        Random_Item = 64
                                elif Force_First_Heart == 0:
                                        if len(Starting_Items) == 1 and Num_Hearts == 0:
                                                Random_Item = 64
                                        else:
                                                Random_Item = random.choice(Possible_Starter_Items)                                                
                                else:                                
                                        Random_Item = random.choice(Possible_Starter_Items)


                                if Random_Item < 8:
                                        for att in Attributes:          
                                                if att.name == "Init_Weapon":                                                        
                                                        if Random_Item == 1:                                               
                                                                att.value = att.value+2
                                                        if Random_Item == 2:                                               
                                                               att.value = att.value+4
                                                        if Random_Item == 3:                                               
                                                               att.value = att.value+8
                                                        if Random_Item == 4:                                               
                                                               att.value = att.value+16
                                                        if Random_Item == 6:                                               
                                                               att.value = att.value+64

                                        

                                elif Random_Item < 16:
                                        for att in Attributes:          
                                                if att.name == "Init_Armor":
                                                        if Random_Item == 9:                                               
                                                                att.value = att.value+2
                                                        if Random_Item == 10:                                               
                                                               att.value = att.value+4
                                                        if Random_Item == 11:                                               
                                                               att.value = att.value+8
                                                        if Random_Item == 12:                                               
                                                               att.value = att.value+16
                                                        if Random_Item == 13:                                               
                                                               att.value = att.value+32
                                                        if Random_Item == 14:                                               
                                                               att.value = att.value+64



                                elif Random_Item < 24:
                                        for att in Attributes:          
                                                if att.name == "Init_Shield":
                                                        if Random_Item == 17:                                               
                                                                att.value = att.value+2
                                                        if Random_Item == 18:                                               
                                                               att.value = att.value+4
                                                        if Random_Item == 19:                                               
                                                               att.value = att.value+8
                                                        if Random_Item == 20:                                               
                                                               att.value = att.value+16
                                                        if Random_Item == 21:                                               
                                                               att.value = att.value+32
                                                        if Random_Item == 22:                                               
                                                               att.value = att.value+64



                                elif Random_Item < 32:
                                        for att in Attributes:          
                                                if att.name == "Init_Boots":
                                                        if Random_Item == 28:                                               
                                                               att.value = att.value+16
                                                               Leather_Boots_Type = "Good"
                                                        if Random_Item == 29:                                               
                                                               att.value = att.value+32
                                                               Leather_Boots_Type = "Good"
                                                        if Random_Item == 30:                                               
                                                               att.value = att.value+64



                                elif Random_Item == 32:
                                        for att in Attributes:          
                                                if att.name == "Init_Fire_Quake":
                                                        att.value = att.value + 48
                                        
                                elif Random_Item == 33:
                                        for att in Attributes:          
                                                if att.name == "Init_Fire_Quake":
                                                        att.value = att.value + 3
                                        
                                elif Random_Item == 34:
                                        for att in Attributes:          
                                                if att.name == "Init_Thunder_Power":
                                                        att.value = att.value + 48
                                        
                                elif Random_Item == 35:
                                        for att in Attributes:          
                                                if att.name == "Init_Thunder_Power":
                                                        att.value = att.value + 2
                                        
                                elif Random_Item == 36:
                                        for att in Attributes:          
                                                if att.name == "Init_Shield_Return":
                                                        att.value = att.value + 32
                                elif Random_Item == 41:
                                        for att in Attributes:          
                                                if att.name == "Init_Charms":
                                                        att.value = att.value + 1
                                        Progression_Items.remove(Random_Item)

                                elif Random_Item == 59:
                                        ### SUPER SECRET ####
                                        
                                        for att in Attributes:          
                                                if att.name == "Init_Rapid_Pad":
                                                        att.value = 8
                                                if att.name == "Jumping1":
                                                        att.value = 78
                                                if att.name == "Jumping2":
                                                        att.value = 113                                                        

                                elif Random_Item == 64:
                                        for att in Attributes:          
                                                if att.name == "Init_Hearts":
                                                        att.value = att.value + 1
                                                        Num_Hearts = Num_Hearts + 1

                                elif Random_Item == 128:
                                        Starting_Money = Starting_Money + 1
                                elif Random_Item == 130:
                                        Starting_Money = Starting_Money + 4
                                elif Random_Item == 132:
                                        Starting_Money = Starting_Money + 7
                                elif Random_Item == 134:
                                        Starting_Money = Starting_Money + 15
                                elif Random_Item == 136:
                                        Starting_Money = Starting_Money + 25
                                elif Random_Item == 138:
                                        Starting_Money = Starting_Money + 35
                                elif Random_Item == 140:
                                        Starting_Money = Starting_Money + 70
                                elif Random_Item == 142:
                                        Starting_Money = Starting_Money + 125
                                elif Random_Item == 144:
                                        Starting_Money = Starting_Money + 175
                                elif Random_Item == 146:
                                        Starting_Money = Starting_Money + 500
                                elif Random_Item == 148:
                                        Starting_Money = Starting_Money + 1000
                                elif Random_Item == 150:
                                        Starting_Money = Starting_Money + 1700
                                                                    


                                All_Checks.remove(Starter)
                                Starting_Items.remove(Starter)                                        
                                
                                All_Items.remove(Random_Item)
                                Possible_Starter_Items.remove(Random_Item)

                                if Random_Item in Problem_Items:
                                        Problem_Items.remove(Random_Item)
                                        
                        

                        while Starting_Money > 0:
                                if Starting_Money > 255:
                                        Starting_Money = Starting_Money - 256
                                        for att in Attributes:          
                                                if att.name == "Init_Money2":
                                                        att.value = att.value + 1
                                else:
                                        for att in Attributes:          
                                                if att.name == "Init_Money":
                                                        att.value = Starting_Money
                                        Starting_Money = 0
                                                
                                        

                        

                        Can_Reach = ["elder_elixer","elder_firestorm","leather_boots","small_spear","chain_mail","wood_shield","medicine","Ocarina_Reward",
                                     "Full_Health_1","Hard_Armor","Knight_Sword","Charmstone_Purchase","Potion","Ladder_Boots",
                                                 "Marine_Boots","Shield_Magic_Shop","Steel_Armor","Shell_Shield","bat_reward"                                        
                                     ]

                        if Leather_Boots_Type == "Bad":
                                if Start_Location == "Right_Swamp":
                                        Random_Check = random.choice(["elder_elixer","elder_firestorm","leather_boots",
                                                                      "small_spear","chain_mail","wood_shield","medicine","Ocarina_Reward",
                                                                      "Full_Health_1","Hard_Armor","Knight_Sword","Charmstone_Purchase","Potion","Ladder_Boots"])
                                        for att in Attributes:
                                                if att.name == Random_Check:
                                                        att.value = 29
                                                        
                                elif Start_Location == "Left_Swamp":
                                        Random_Check = random.choice(["Marine_Boots","Shield_Magic_Shop","Potion","Steel_Armor","Shell_Shield","bat_reward"])
                                        for att in Attributes:
                                                if att.name == Random_Check:
                                                        att.value = 29
                                else:
                                        Random_Check = random.choice(Can_Reach)
                                        for att in Attributes:
                                                if att.name == Random_Check:
                                                        att.value = 29
                                                        
                                All_Checks.remove(Random_Check)
                                Can_Reach.remove(Random_Check)
                                                               
                                All_Items.remove(29)
                                        
                                        
                                        
                                

                        Heart_Chest = 0
                        Quake = 0
                        Elixer = 0
                        Poseidon = 0
                        Oasis_Boots = 0
                        Well = 0
                        Pyramid_Main = 0
                        Pyramid_Extra = 0 
                        Moon = 0
                        Star = 0
                        
                        Begonia = 0
                        Blacksmith = 0
                        Teh_Urn = 0
                        Sky = 0
                        Charm = 0
                        
                        Childam = 0
                        Ice_Castle = 0
                        Bomber = 0

                        


                        

                        Bracelet_Items = [54,55,58]
                        Hint_Lady_Items = [40,49,50,51,52,53,54,55,56,57,58]

                        Charm_Guy_Items = []


                        
                        
                        while len(Progression_Items) > 0:

                                Random_Check = random.choice(Can_Reach)

                                Random_Item = random.choice(Progression_Items)
                                        

                                if Random_Check == "Bracelet_Item":
                                        if len(Bracelet_Items) > 0:
                                                Random_Item = random.choice(Bracelet_Items)
                                        else:
                                                while (Random_Check == "Bracelet_Item"):
                                                        Random_Check = random.choice(Can_Reach)
                                                        
                                                        
                                                
                                if Random_Check == "Hint_Lady":
                                        if len(Hint_Lady_Items) > 0:
                                                Random_Item = random.choice(Hint_Lady_Items)
                                        else:
                                                while(Random_Check == "Hint_Lady"):
                                                        Random_Check = random.choice(Can_Reach)
                                                        

                                if Random_Item == 41:
                                        while Random_Check in ["leather_boots","medicine","small_spear","chain_mail","wood_shield",
                                                                  "Knight_Sword","Hard_Armor","Charmstone_Purchase","Potion","Ladder_Boots",
                                                                  "Marine_Boots","Shield_Magic_Shop","Shell_Shield","Steel_Armor",
                                                                  "excalibur","steel_shield","Ceramic_Boots","Battle_Spear",
                                                                  "Knight_Armor","Knight_Shield","Holy_Water","Flame_Shield",
                                                                  "Flame_Armor","Hi_Potion","Elixer_Shop","Ocarina_Reward","bat_reward"]:
                                                Random_Check = random.choice(Can_Reach)
                                                
                                                
                                for att in Attributes:
                                        if att.name == Random_Check:
                                                att.value = Random_Item

                                                
                                All_Checks.remove(Random_Check)
                                Can_Reach.remove(Random_Check)

                                
                                Progression_Items.remove(Random_Item)                                
                                All_Items.remove(Random_Item)

                                if Random_Check in ["Charm_Guy_1","Charm_Guy_2","Charm_Guy_3","Charm_Guy_4","Charm_Guy_5"]:
                                        if len(Charm_Guy_Items) < 3:
                                                Charm_Guy_Items = Charm_Guy_Items + [Random_Check]


                                if Random_Item in Bracelet_Items:
                                        Bracelet_Items.remove(Random_Item)
                                if Random_Item in Hint_Lady_Items:
                                        Hint_Lady_Items.remove(Random_Item)

                                

                                if Random_Item == 40:
                                        Can_Reach = Can_Reach + ["Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5"]
                                        if Heart_Chest == 0:
                                                Can_Reach = Can_Reach + ['Heart_Chest']
                                                Heart_Chest = 1
                                        
                                if Random_Item == 5:
                                        if Random_Check in ["Heart_Chest","Potion","Quake","Power","Elixer_Chests"]:
                                                Trident_Location = "Somewhere"
                                                
                                        elif Random_Check in ["elder_elixer","elder_firestorm","leather_boots","small_spear","chain_mail","wood_shield","medicine",
                                                            "Ocarina_Reward","Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5"]:
                                               Trident_Location = "Alsedo"
                                                
                                        elif Random_Check in ["Hard_Armor","Knight_Sword","excalibur","steel_shield","Charmstone_Purchase","Ladder_Boots",
                                                              "Charm_Guy_1","Charm_Guy_2","Charm_Guy_3","Charm_Guy_4","Charm_Guy_5","Full_Health_1"]:
                                               Trident_Location = "Pura"
                                               
                                        elif Random_Check in ["Marine_Boots","Shield_Magic_Shop","Steel_Armor","Shell_Shield","bat_reward",
                                                               "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6"]:
                                               Trident_Location = "Lilly"
                                               
                                        elif Random_Check in ["Battle_Spear","Ceramic_Boots","Knight_Armor","Knight_Shield","Holy_Water",
                                                             "Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1","Old_Axe"]:
                                               Trident_Location = "Childam"
                                               
                                        elif Random_Check in ["Shield_Magic_Chest",
                                                              "Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid","Big_Mummy_1",
                                                              "Pygmy_Shield", "Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4",
                                                              "Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7",                                
                                                              "Pyramid_Item_8","Charmstone_Chest",
                                                              "Flame_Shield","Flame_Armor","Hi_Potion","Elixer_Shop","Fire_Urn","Legend_Sword"
                                                              ]:
                                               Trident_Location = "Desert"
                                        else:
                                               print("ERROR!")
                                               Trident_Location = "Error!"

                                               
                                        Can_Reach = Can_Reach + ["Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money",
                                                                      "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Hint_Lady"]
                                        if Heart_Chest == 0:
                                                Can_Reach = Can_Reach + ['Heart_Chest']
                                                Heart_Chest = 1
                                if Random_Item == 56:
                                        Can_Reach = Can_Reach + ["excalibur","steel_shield"]                                         
                                if Random_Item == 41:
                                        Charm = Charm + 1
                                        if Charm == 2:
                                                Can_Reach = Can_Reach + ["Charm_Guy_1","Charm_Guy_2","Charm_Guy_3","Charm_Guy_4","Charm_Guy_5"]                                        
                                if Random_Item == 26:
                                        if Random_Check in ["Heart_Chest","Potion","Quake","Elixer_Chests","Power"]:
                                                Oasis_Boots_Location = "Somewhere"
                                                
                                        elif Random_Check in ["elder_elixer","elder_firestorm","leather_boots","small_spear","chain_mail","wood_shield","medicine",
                                                            "Ocarina_Reward","Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5"]:
                                               Oasis_Boots_Location = "Alsedo"
                                                
                                        elif Random_Check in ["Hard_Armor","Knight_Sword","excalibur","steel_shield","Charmstone_Purchase","Ladder_Boots",
                                                              "Charm_Guy_1","Charm_Guy_2","Charm_Guy_3","Charm_Guy_4","Charm_Guy_5","Full_Health_1"]:
                                               Oasis_Boots_Location = "Pura"
                                                
                                        elif Random_Check in ["Marine_Boots","Shield_Magic_Shop","Steel_Armor","Shell_Shield","bat_reward",
                                                              "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6"]:
                                               Oasis_Boots_Location = "Lilly"
                                        elif Random_Check in ["Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money",
                                                              "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Hint_Lady","Big_Fish_1",
                                                              "Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return"]:
                                               Oasis_Boots_Location = "Underwater"
                                        elif Random_Check in ["Battle_Spear","Ceramic_Boots","Knight_Armor","Knight_Shield","Holy_Water",
                                                             "Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1",
                                                              "Old_Axe"]:
                                               Oasis_Boots_Location = "Childam"
                                        else:
                                               print("ERROR!")
                                               Oasis_Boots_Location = "Error!"
                                               
                                        Can_Reach = Can_Reach + ["Shield_Magic_Chest"]
                                        if Quake == 0:
                                                Can_Reach = Can_Reach + ['Quake']
                                                Quake = 1
                                if Random_Item == 27:
                                        if Quake == 0:
                                                Can_Reach = Can_Reach + ['Quake']
                                                Quake = 1
                                if Random_Item == 25:
                                        if Quake == 0:
                                                Can_Reach = Can_Reach + ['Quake']
                                                Quake = 1
                                if Random_Item == 49:
                                        Can_Reach = Can_Reach + ["Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6"]
                                        if Elixer == 0:
                                                Can_Reach = Can_Reach + ['Elixer_Chests']
                                                Elixer = 1
                                        if Heart_Chest == 0:
                                                Can_Reach = Can_Reach + ['Heart_Chest']
                                                Heart_Chest = 1

                                if Random_Item == 58 or Random_Item == 37 or Random_Item == 1 or Random_Item == 4 or Random_Item == 54 or Random_Item == 55:                                        
                                        if Random_Item == 58:
                                                Childam = Childam + 1
                                                Ice_Castle = Ice_Castle + 1
                                                Bomber = Bomber + 1
                                                
                                        if Random_Item == 1 or Random_Item == 4:
                                                Childam = Childam + .5
                                                Ice_Castle = Ice_Castle + .5
                                                Bomber = Bomber + .5
                                                
                                        if Random_Item == 37:
                                                Ice_Castle = Ice_Castle + 1
                                                
                                        if Random_Item == 54 or Random_Item == 55:
                                                Bomber = Bomber + 1

                                        if Childam >= 1.5:   
                                                Can_Reach = Can_Reach + ["Ceramic_Boots","Battle_Spear","Knight_Armor","Knight_Shield","Holy_Water"]
 
                                        if Ice_Castle >= 2.5:
                                                Can_Reach  = Can_Reach + ["Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1"]                                                
                                                if Heart_Chest == 0:
                                                        Can_Reach = Can_Reach + ['Heart_Chest']
                                                        Heart_Chest = 1
                                                        
                                        if Bomber >= 3.5:
                                                Can_Reach = Can_Reach + ["Old_Axe"]
                                                        
                                if Random_Item == 5 or Random_Item == 50:
                                        Poseidon = Poseidon + 1
                                        if Poseidon == 2:
                                                Can_Reach = Can_Reach + ["Return"]
                                                
                                                        
                                if Random_Item == 5 or Random_Item == 50 or Random_Item == 27 or Random_Item == 37:
                                        if Random_Item == 5 or Random_Item == 50:
                                                Oasis_Boots = Oasis_Boots + 1
                                        if Random_Item == 27 or Random_Item == 37:
                                                Oasis_Boots = Oasis_Boots + .5        
                                        if Oasis_Boots >= 2.5:
                                                Can_Reach = Can_Reach + ["Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8"]
                                        if Elixer == 0:
                                                Can_Reach = Can_Reach + ['Elixer_Chests']                                                        
                                                Elixer = 1
                                                
                                if Random_Item == 26 or Random_Item == 5:
                                        Well = Well + 1
                                        if Well == 2:
                                                Can_Reach = Can_Reach + ["Sun_Key"]
                                                
                                if Random_Item == 26 or Random_Item == 51:
                                        Pyramid_Main = Pyramid_Main + 1
                                        if Pyramid_Main == 2 and Pyramid_Extra < 6:
                                                Can_Reach = Can_Reach + ["Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid","Big_Mummy_1"]
                                                if Elixer == 0:
                                                        Can_Reach = Can_Reach + ['Elixer_Chests']
                                                        Elixer = 1
                                                        
                                if Random_Item == 26 or Random_Item == 53 or Random_Item == 7 or Random_Item == 15 or Random_Item == 23 or Random_Item == 31:
                                        Pyramid_Extra = Pyramid_Extra + 1
                                        if Pyramid_Extra == 6:
                                                Can_Reach = Can_Reach + ["Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4",
                                                                         "Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7","Pyramid_Item_8","Charmstone_Chest"]
                                                if Pyramid_Main < 2:
                                                        Can_Reach = Can_Reach + ["Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3"
                                                                                 ,"Star_Key_4","Star_Key_5","Secret_Pyramid"]
                                                        Pyramid_Main = 3
                                                        if Elixer == 0:
                                                                Can_Reach = Can_Reach + ['Elixer_Chests']
                                                                Elixer = 1
                                                                
                                if Random_Item == 26 or Random_Item == 52:
                                        Moon = Moon + 1
                                        if Moon == 2:
                                                Can_Reach = Can_Reach + ["Pygmy_Shield"]
                                if Random_Item == 26 or Random_Item == 53:
                                        Star = Star + 1
                                        if Star == 2:
                                                Can_Reach = Can_Reach + ["Power","Bracelet_Item"]
                                
                                if Random_Item == 54 or Random_Item == 55 or Random_Item == 58 or Random_Item == 26 or Random_Item == 53:
                                        Begonia = Begonia + 1
                                        if Begonia == 5:
                                                Can_Reach = Can_Reach + ["Flame_Shield","Flame_Armor","Hi_Potion","Elixer_Shop"]
                                if Random_Item == 54 or Random_Item == 55 or Random_Item == 58 or Random_Item == 26 or Random_Item == 53 or Random_Item == 57:
                                        Blacksmith = Blacksmith + 1
                                        if Blacksmith == 6:
                                                Can_Reach = Can_Reach + ["Legend_Sword"]
                                                
                                if Random_Item == 26 or Random_Item == 53 or Random_Item == 7 or Random_Item == 15 or Random_Item == 23 or Random_Item == 31 or Random_Item == 54 or Random_Item == 						55 or Random_Item == 58:                                        
                                        Teh_Urn = Teh_Urn + 1
                                        if Teh_Urn == 9:
                                                Can_Reach = Can_Reach + ["Fire_Urn"]

                        



                        if len(Charm_Guy_Items) < 3:
                                if "Charm_Guy_1" not in Charm_Guy_Items:
                                        Charm_Guy_Items = Charm_Guy_Items + ["Charm_Guy_1"]
                        if len(Charm_Guy_Items) < 3:
                                if "Charm_Guy_2" not in Charm_Guy_Items:
                                        Charm_Guy_Items = Charm_Guy_Items + ["Charm_Guy_2"]
                        if len(Charm_Guy_Items) < 3:
                                if "Charm_Guy_3" not in Charm_Guy_Items:
                                        Charm_Guy_Items = Charm_Guy_Items + ["Charm_Guy_3"]
                        if len(Charm_Guy_Items) < 3:
                                if "Charm_Guy_4" not in Charm_Guy_Items:
                                        Charm_Guy_Items = Charm_Guy_Items + ["Charm_Guy_4"]
                        if len(Charm_Guy_Items) < 3:
                                if "Charm_Guy_5" not in Charm_Guy_Items:
                                        Charm_Guy_Items = Charm_Guy_Items + ["Charm_Guy_5"]
                                        

 
                        
                                
                        Problem_Checks_Ok = ["Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5","Elixer_Chests",
                                                              "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6",
                                                              "Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money",
                                                              "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Big_Fish_1",
                                                              "Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return",
                                                              "Quake","Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1","Old_Axe",
                                                              "Shield_Magic_Chest","Sun_Key","Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid",
                                                              "Big_Mummy_1","Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4",
                                                              "Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7","Pyramid_Item_8","Charmstone_Chest",
                                                              "Legend_Boots","Legend_Shield","Legend_Armor"]



                        while len(Problem_Items) > 0:
                                Random_Item = random.choice(Problem_Items)
                                Random_Check = random.choice(Problem_Checks_Ok)

                                
                                while Random_Check not in All_Checks:
                                        Random_Check = random.choice(Problem_Checks_Ok)
                                                
                                for att in Attributes:
                                        if att.name == Random_Check:
                                                att.value = Random_Item

                                
                                     
                                Problem_Items.remove(Random_Item)
                                
                                Problem_Checks_Ok.remove(Random_Check)
                              
                                All_Items.remove(Random_Item)

                                All_Checks.remove(Random_Check)



                        

                                

                        Healing_Items = [41,42,46]
                        Shops = ["leather_boots","medicine","small_spear","chain_mail","wood_shield",
                                                                  "Knight_Sword","Hard_Armor","Charmstone_Purchase","Potion","Ladder_Boots",
                                                                  "Marine_Boots","Shield_Magic_Shop","Shell_Shield","Steel_Armor",
                                                                  "excalibur","steel_shield","Ceramic_Boots","Battle_Spear",
                                                                  "Knight_Armor","Knight_Shield","Holy_Water","Flame_Shield",
                                                                  "Flame_Armor","Hi_Potion","Elixer_Shop"
                                                                  ]
                        
                        while len(Healing_Items) > 0:
                                Random_Item = random.choice(Healing_Items)
                                Random_Check = random.choice(Shops)
                                        
                                while Random_Check not in All_Checks:
                                                Random_Check = random.choice(Shops)
                                                
                                for att in Attributes:
                                        if att.name == Random_Check:
                                                att.value = Random_Item
                                                
                                Healing_Items.remove(Random_Item)
                                Shops.remove(Random_Check)
                                
                                All_Items.remove(Random_Item)                                
                                All_Checks.remove(Random_Check)




                                

                        Deep_Checks = ["Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return",

                                      "Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1","Old_Axe",

                                      "Sun_Key","Moon_Key","Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid","Big_Mummy_1","Pygmy_Shield",

                                      "Power","Flame_Shield","Flame_Armor","Hi_Potion","Elixer_Shop","Fire_Urn","Legend_Sword",

                                      "Charm_Guy_1","Charm_Guy_2","Charm_Guy_3","Charm_Guy_4","Charm_Guy_5",

                                      "Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4","Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7",                                
                                                                
                                      "Pyramid_Item_8","Charmstone_Chest",
					
				      "leather_boots","small_spear","chain_mail","wood_shield","medicine","Hard_Armor","Knight_Sword",

				      "excalibur","steel_shield","Charmstone_Purchase","Potion","Ladder_Boots","Marine_Boots","Shield_Magic_Shop",

			              "Steel_Armor","Shell_Shield","Battle_Spear","Ceramic_Boots","Knight_Armor","Knight_Shield","Holy_Water"

					]

                        Legend_Items = [0,8,16,24]

                        
                        while len(Legend_Items) > 0:
                                Random_Check = random.choice(Deep_Checks)
                                Random_Item = random.choice(Legend_Items)
                                
                                while Random_Check not in All_Checks:
                                                Random_Check = random.choice(Deep_Checks)
                                      
                                for att in Attributes:
                                        if att.name == Random_Check:
                                                att.value = Random_Item                                        

                                Deep_Checks.remove(Random_Check)
                                Legend_Items.remove(Random_Item)
                                
                                All_Items.remove(Random_Item)
                                All_Checks.remove(Random_Check)




                        if "Hint_Lady" in All_Checks:
                                for att in Attributes:
                                        if att.name == "Hint_Lady":
                                                att.value = 42
                                                All_Checks.remove("Hint_Lady")                        
                                                All_Items.remove(42)


                        
                        while len(All_Checks) > 0:
                                Random_Item = random.choice(All_Items)
                                Random_Check = random.choice(All_Checks)

                                if Random_Item == 41:
                                        while (Random_Check == "Ocarina_Reward") or (Random_Check == "bat_reward"):
                                                Random_Check = random.choice(All_Checks)                                
                                
                                for att in Attributes:
                                        if att.name == Random_Check:
                                                att.value = Random_Item
                                                
                                All_Checks.remove(Random_Check)
                                All_Items.remove(Random_Item)

                        

                                

                        
                                ### Elder Item ###
                        Sphinx_Question_One_Possible =  [ 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,
                                                         10,11,12,13,14,15,16,17,18,19,
                                                         20,21,22,23,24,25,26,27,28,29,
                                                         30,31,32,33,34,35,36,37,
                                                         40,41,42,43,44,45,46,      49,
                                                         50,51,52,53,54,55,56,57,58,59       
                                                         ]

                                ### Wanderer Shop ###      
                        Sphinx_Question_Two_Possible =  [ 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,
                                                         10,11,12,13,14,15,16,17,18,19,
                                                         20,21,22,23,24,25,26,27,28,29,
                                                         30,31,32,33,34,35,36,37,
                                                         40,41,42,43,44,45,46,      49,
						         50,51,52,53,54,55,56,57,58,59      
                                                         ]
                        
                                ## Bat Item ###
                        Sphinx_Question_Three_Possible =  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9,
                                                         10,11,12,13,14,15,16,17,18,19,
                                                         20,21,22,23,24,25,26,27,28,29,
                                                         30,31,32,33,34,35,36,37,
                                                         40,41,42,43,44,45,46,49,      
                                                         50,51,52,53,54,55,56,57,58,59      
                                                         ]

                        Charmstone_Price = [0,1,2]
                        Random_Price = random.choice(Charmstone_Price)

                        Lilly_Name = [0,1,2]
                        Random_Lilly_Name = random.choice(Lilly_Name)

                        Myc_Name = [0,1,2]
                        Random_Myc_Name = random.choice(Myc_Name)
                        
                        Elf_Name = [0,1,2]
                        Random_Elf_Name = random.choice(Elf_Name)

                        Sun_Key_Name = [0,1,2]
                        Random_Key_Name = random.choice(Sun_Key_Name)

                        Oasis_Boots_Name = [0,1,2]
                        Random_Boot_Name = random.choice(Oasis_Boots_Name)
                        

                        for att_1 in Attributes:
                                        
                            
                                if att_1.name == "Oasis_Boots_Hint_LOCATION":
                                        if Oasis_Boots_Location == "Alsedo":
                                                att_1.value =   64
                                        if Oasis_Boots_Location == "Pura":
                                                att_1.value =   90
                                        if Oasis_Boots_Location == "Lilly":
                                                att_1.value =   81
                                        if Oasis_Boots_Location == "Underwater":
                                                att_1.value =   219
                                        if Oasis_Boots_Location == "Childam":
                                                att_1.value = 68
                                        if Oasis_Boots_Location == "Somewhere":
                                                att_1.value = 201

                                if att_1.name == "Trident_Hint_LOCATION":
                                        if Trident_Location == "Alsedo":
                                                att_1.value =   64
                                        if Trident_Location == "Pura":
                                                att_1.value =   90
                                        if Trident_Location == "Lilly":
                                                att_1.value =   81
                                        if Trident_Location == "Childam":
                                                att_1.value = 68
                                        if Trident_Location == "Desert":
                                                att_1.value = 74
                                        if Trident_Location == "Somewhere":
                                                att_1.value = 201

                                if att_1.name == "Oasis_Boots_Name_1":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 79
                                        if Random_Boot_Name == 1:
                                                att_1.value = 83
                                        if Random_Boot_Name == 2:
                                                att_1.value = 72
                                if att_1.name == "Oasis_Boots_Name_2":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 97
                                        if Random_Boot_Name == 1:
                                                att_1.value = 110
                                        if Random_Boot_Name == 2:
                                                att_1.value = 97
                                if att_1.name == "Oasis_Boots_Name_3":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 97
                                        if Random_Boot_Name == 2:
                                                att_1.value = 118
                                if att_1.name == "Oasis_Boots_Name_4":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 105
                                        if Random_Boot_Name == 1:
                                                att_1.value = 107
                                        if Random_Boot_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Oasis_Boots_Name_5":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 101
                                        if Random_Boot_Name == 2:
                                                att_1.value = 110

                                if att_1.name == "Sun_Key_Name_1":
                                        if Random_Key_Name == 0:
                                                att_1.value = 83
                                        if Random_Key_Name == 1:
                                                att_1.value = 83
                                        if Random_Key_Name == 2:
                                                att_1.value = 82
                                if att_1.name == "Sun_Key_Name_2":
                                        if Random_Key_Name == 0:
                                                att_1.value = 117
                                        if Random_Key_Name == 1:
                                                att_1.value = 111
                                        if Random_Key_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sun_Key_Name_3":
                                        if Random_Key_Name == 0:
                                                att_1.value = 110
                                        if Random_Key_Name == 1:
                                                att_1.value = 108
                                        if Random_Key_Name == 2:
                                                att_1.value = 100
                                        
                                if att_1.name == "Elf_Queen_Name_1":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 76
                                        if Random_Elf_Name == 1:
                                                att_1.value = 75
                                        if Random_Elf_Name == 2:
                                                att_1.value = 77
                                if att_1.name == "Elf_Queen_Name_2":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 97
                                        if Random_Elf_Name == 1:
                                                att_1.value = 105
                                        if Random_Elf_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Elf_Queen_Name_3":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 121
                                        if Random_Elf_Name == 1:
                                                att_1.value = 114
                                        if Random_Elf_Name == 2:
                                                att_1.value = 109
                                if att_1.name == "Elf_Queen_Name_4":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 108
                                        if Random_Elf_Name == 1:
                                                att_1.value = 97
                                        if Random_Elf_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Elf_Queen_Name_5":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 97
                                        if Random_Elf_Name == 1:
                                                att_1.value = 32
                                        if Random_Elf_Name == 2:
                                                att_1.value = 32


                                                
                                if att_1.name == "Lilypad_Town_Name_1":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 65
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 83
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 76
                                if att_1.name == "Lilypad_Town_Name_2":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 110
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 119
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Lilypad_Town_Name_3":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 107
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 97
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 108
                                if att_1.name == "Lilypad_Town_Name_4":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 108
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 109
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 116
                                if att_1.name == "Lilypad_Town_Name_5":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 98
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 112
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 119
                                if att_1.name == "Lilypad_Town_Name_6":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 116
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 121
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 110

                                if att_1.name == "Myconid_Name_1":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 70
                                        if Random_Myc_Name == 1:
                                                att_1.value = 77
                                        if Random_Myc_Name == 2:
                                                att_1.value = 84
                                if att_1.name == "Myconid_Name_2":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                        if Random_Myc_Name == 1:
                                                att_1.value = 117
                                        if Random_Myc_Name == 2:
                                                att_1.value = 114
                                if att_1.name == "Myconid_Name_3":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 110
                                        if Random_Myc_Name == 1:
                                                att_1.value = 115
                                        if Random_Myc_Name == 2:
                                                att_1.value = 117
                                if att_1.name == "Myconid_Name_4":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 45
                                        if Random_Myc_Name == 1:
                                                att_1.value = 104
                                        if Random_Myc_Name == 2:
                                                att_1.value = 102
                                if att_1.name == "Myconid_Name_5":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 71
                                        if Random_Myc_Name == 1:
                                                att_1.value = 101
                                        if Random_Myc_Name == 2:
                                                att_1.value = 102
                                if att_1.name == "Myconid_Name_6":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                        if Random_Myc_Name == 1:
                                                att_1.value = 121
                                        if Random_Myc_Name == 2:
                                                att_1.value = 108
                                if att_1.name == "Myconid_Name_7":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 121
                                        if Random_Myc_Name == 1:
                                                att_1.value = 101
                                        if Random_Myc_Name == 2:
                                                att_1.value = 101                                        
                                        
                                if att_1.name == "Charmstone_Price3":
                                        att_1.value = att_1.value + Random_Price
                                        
                                if att_1.name == "Ocarina_Reward":
                                        for att_2 in Attributes:
                                                if att_2.name =="Ocarina_Text":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Sonia_Item":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Ocarina_Cave_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Demo_Hearts":
                                        for att_2 in Attributes:
                                                if att_2.name =="Init_Hearts":
                                                        att_1.value = att_2.value
                                if att_1.name == "Fire_Urn":
                                        for att_2 in Attributes:
                                                if att_2.name =="Fire_Urn_Text":
                                                        att_2.value = att_1.value
                                if att_1.name == "Full_Health_1":
                                        for att_2 in Attributes:
                                                if att_2.name =="Sewer_HINT":
                                                        att_2.value = att_1.value
                                if att_1.name == "Power":
                                        for att_2 in Attributes:
                                                if att_2.name =="Sphinx_Hint_Text34":
                                                        att_2.value = att_1.value
                                if att_1.name == "Big_Bear1":
                                        for att_2 in Attributes:
                                                if att_2.name =="Big_Bear2":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Bear3":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Bear4":
                                                        att_2.value = att_1.value
                                if att_1.name == "Big_Fish_1":
                                        for att_2 in Attributes:
                                                if att_2.name =="Big_Fish_2":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Fish_3":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Fish_4":
                                                        att_2.value = att_1.value
                                if att_1.name == "Big_Mummy_1":
                                        for att_2 in Attributes:
                                                if att_2.name =="Big_Mummy_2":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Mummy_3":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Big_Mummy_4":
                                                        att_2.value = att_1.value
                                if att_1.name == "Hint_Lady":
                                        for att_2 in Attributes:
                                                if att_2.name =="Hint_Lady_Item_TEXT":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Hint_Lady_Intro_ITEM_SYNCH":
                                                        att_2.value = att_1.value                                                        
                                if att_1.name == "Legend_Sword":
                                        for att_2 in Attributes:
                                                if att_2.name =="Legend_Item":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Blacksmith_ITEM":
                                                        att_2.value = att_1.value
                                if att_1.name == "Bracelet_Item":
                                        for att_2 in Attributes:
                                                if att_2.name =="Bracelet_Text":
                                                        att_2.value = att_1.value
                                if att_1.name == "leather_boots":
                                        for att_2 in Attributes:
                                                if att_2.name =="Leather_Boots_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "medicine":
                                        for att_2 in Attributes:
                                                if att_2.name =="Medecine_Sprite":
                                                        att_2.value = 2*att_1.value
                                                if att_2.name =="Fellisimo_Item":
                                                        att_2.value = att_1.value
                                if att_1.name == "small_spear":
                                        for att_2 in Attributes:
                                                if att_2.name =="Small_Spear_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "chain_mail":
                                        for att_2 in Attributes:
                                                if att_2.name =="Chailmail_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "wood_shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="Wood_Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "excalibur":
                                        for att_2 in Attributes:
                                                if att_2.name =="Excalibur_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "steel_shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="SteelShield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Knight_Sword":
                                        for att_2 in Attributes:
                                                if att_2.name =="Knight_Sword_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Hard_Armor":
                                        for att_2 in Attributes:
                                                if att_2.name =="Hard_Armor_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Potion":
                                        for att_2 in Attributes:
                                                if att_2.name =="Potion_Sprite_Pura":
                                                        att_2.value = 2*att_1.value
                                                if att_2.name =="Potion_Sprite_Pad":
                                                        att_2.value = 2*att_1.value
                                                if att_2.name =="Potion_Sprite_Pura2":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Charmstone_Purchase":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_sprite":
                                                        att_2.value = 2*att_1.value
                                                if att_2.name =="Charm_sprite_2":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Ladder_Boots":
                                        for att_2 in Attributes:
                                                if att_2.name =="Ladder_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Marine_Boots":
                                        for att_2 in Attributes:
                                                if att_2.name =="Marine_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Shield_Magic_Shop":
                                        for att_2 in Attributes:
                                                if att_2.name =="Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Steel_Armor":
                                        for att_2 in Attributes:
                                                if att_2.name =="Steel_Armor_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Shell_Shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="Shell_Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Battle_Spear":
                                        for att_2 in Attributes:
                                                if att_2.name =="Battle_Spear_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Knight_Armor":
                                        for att_2 in Attributes:
                                                if att_2.name =="Knight_Armor_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Ceramic_Boots":
                                        for att_2 in Attributes:
                                                if att_2.name =="Ceramic_Boots_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Knight_Shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="Knight_Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Knight_Shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="Knight_Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Holy_Water":
                                        for att_2 in Attributes:
                                                if att_2.name =="HolyWater_Sprite":
                                                        att_2.value = 2*att_1.value
                                                if att_2.name =="HolyWater_Sprite2":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Flame_Shield":
                                        for att_2 in Attributes:
                                                if att_2.name =="Flame_Shield_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Flame_Armor":
                                        for att_2 in Attributes:
                                                if att_2.name =="Flame_Armor_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Hi_Potion":
                                        for att_2 in Attributes:
                                                if att_2.name =="HiPotion_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Elixer_Shop":
                                        for att_2 in Attributes:
                                                if att_2.name =="Elixer_Sprite":
                                                        att_2.value = 2*att_1.value
                                if att_1.name == "Charm_Guy_1":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_Items_3":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Charm_Hint_One_28":
                                                        att_2.value = att_1.value                                      
                                if att_1.name == "Charm_Guy_2":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_Items_9":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Charm_Hint_Two_28":
                                                        att_2.value = att_1.value
                                if att_1.name == "Charm_Guy_3":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_Items_15":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Charm_Hint_Three_28":
                                                        att_2.value = att_1.value
                                if att_1.name == "Charm_Guy_4":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_Items_21":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Charm_Hint_Four_28":
                                                        att_2.value = att_1.value
                                if att_1.name == "Charm_Guy_5":
                                        for att_2 in Attributes:
                                                if att_2.name =="Charm_Items_26":
                                                        att_2.value = att_1.value
                                                if att_2.name =="Charm_HINT_FIVE":
                                                        att_2.value = att_1.value
                                                        
                                if att_1.name == "CharmGuy_Sprite_1":
                                        if "Charm_Guy_1" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_1":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_1")
                                                
                                        elif "Charm_Guy_2" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_2":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_2")
                                        elif "Charm_Guy_3" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_3":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_3")
                                        elif "Charm_Guy_4" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_4":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_4")
                                        elif "Charm_Guy_5" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_5":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_5")

                                if att_1.name == "CharmGuy_Sprite_2":
                                        if "Charm_Guy_1" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_1":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_1")
                                                
                                        elif "Charm_Guy_2" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_2":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_2")
                                        elif "Charm_Guy_3" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_3":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_3")
                                        elif "Charm_Guy_4" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_4":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_4")
                                        elif "Charm_Guy_5" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_5":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_5")

                                if att_1.name == "CharmGuy_Sprite_3":
                                        if "Charm_Guy_1" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_1":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_1")
                                                
                                        elif "Charm_Guy_2" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_2":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_2")
                                        elif "Charm_Guy_3" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_3":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_3")
                                        elif "Charm_Guy_4" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_4":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_4")
                                        elif "Charm_Guy_5" in Charm_Guy_Items:
                                                for att_2 in Attributes:
                                                        if att_2.name == "Charm_Guy_5":
                                                                att_1.value = 2*att_2.value
                                                Charm_Guy_Items.remove("Charm_Guy_5")
                                        
                                        
                                        
                                if att_1.name == "Sphinx_Question_One_Wrong1":
                                        for att_2 in Attributes:
                                                if att_2.name =="elder_elixer":
                                                        att_1.value = att_2.value
                                        if att_1.value in Sphinx_Question_One_Possible:
                                                Sphinx_Question_One_Possible.remove(att_1.value) 
                                if att_1.name == "Sphinx_Question_One_Wrong2":
                                        for att_2 in Attributes:
                                                if att_2.name =="elder_firestorm":
                                                        att_1.value = att_2.value
                                        if att_1.value in Sphinx_Question_One_Possible:
                                                Sphinx_Question_One_Possible.remove(att_1.value)
                                if att_1.name == "Sphinx_Question_Two_Wrong1":
                                        for att_2 in Attributes:
                                                if att_2.name =="excalibur":
                                                        att_1.value = att_2.value
                                        if att_1.value in Sphinx_Question_Two_Possible:
                                                Sphinx_Question_Two_Possible.remove(att_1.value) 
                                if att_1.name == "Sphinx_Question_Two_Wrong2":
                                        for att_2 in Attributes:
                                                if att_2.name =="steel_shield":
                                                        att_1.value = att_2.value
                                        if att_1.value in Sphinx_Question_Two_Possible:
                                                Sphinx_Question_Two_Possible.remove(att_1.value)
                                if att_1.name == "Sphinx_Question_Three_Correct":
                                        for att_2 in Attributes:
                                                if att_2.name =="bat_reward":
                                                        att_1.value = att_2.value
                                        if att_1.value in Sphinx_Question_Three_Possible:
                                                Sphinx_Question_Three_Possible.remove(att_1.value)
                                if att_1.name == "Sphinx_Question_Four_Correct":
                                        att_1.value = att_1.value+Random_Price                                       
                                        Charmstone_Price.remove(Random_Price)
                                        
                                
                                if att_1.name == "Sphinx_Question_Dwarf_Right_1":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 65
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 83
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 76
                                if att_1.name == "Sphinx_Question_Dwarf_Right_2":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 110
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 119
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Dwarf_Right_3":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 107
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 97
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Dwarf_Right_4":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 108
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 109
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Dwarf_Right_5":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 98
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 112
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 119
                                if att_1.name == "Sphinx_Question_Dwarf_Right_6":
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 116
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 121
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 110

                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_1":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 65
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 83
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 76
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_2":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 110
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 119
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_3":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 107
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 97
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_4":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 108
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 109
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_5":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 98
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 112
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 119
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong1_6":
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 116
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 121
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 110

                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_1":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 65
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 83
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 76
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_2":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 110
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 119
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_3":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 107
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 97
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_4":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 108
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 109
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_5":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 98
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 112
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 119
                                if att_1.name == "Sphinx_Question_Dwarf_Wrong2_6":
                                        if Random_Lilly_Name == 2:
                                                att_1.value = 116
                                        if Random_Lilly_Name == 0:
                                                att_1.value = 121
                                        if Random_Lilly_Name == 1:
                                                att_1.value = 110

                                if att_1.name == "Sphinx_Question_Myc_Right1":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 70
                                        if Random_Myc_Name == 1:
                                                att_1.value = 77
                                        if Random_Myc_Name == 2:
                                                att_1.value = 84
                                if att_1.name == "Sphinx_Question_Myc_Right2":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                        if Random_Myc_Name == 1:
                                                att_1.value = 117
                                        if Random_Myc_Name == 2:
                                                att_1.value = 114
                                if att_1.name == "Sphinx_Question_Myc_Right3":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 110
                                        if Random_Myc_Name == 1:
                                                att_1.value = 115
                                        if Random_Myc_Name == 2:
                                                att_1.value = 117
                                if att_1.name == "Sphinx_Question_Myc_Right4":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 45
                                        if Random_Myc_Name == 1:
                                                att_1.value = 104
                                        if Random_Myc_Name == 2:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Right5":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 71
                                        if Random_Myc_Name == 1:
                                                att_1.value = 101
                                        if Random_Myc_Name == 2:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Right6":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                        if Random_Myc_Name == 1:
                                                att_1.value = 121
                                        if Random_Myc_Name == 2:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Myc_Right7":
                                        if Random_Myc_Name == 0:
                                                att_1.value = 121
                                        if Random_Myc_Name == 1:
                                                att_1.value = 101
                                        if Random_Myc_Name == 2:
                                                att_1.value = 101

                                if att_1.name == "Sphinx_Question_Myc_Wrong1":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 70
                                        if Random_Myc_Name == 2:
                                                att_1.value = 77
                                        if Random_Myc_Name == 0:
                                                att_1.value = 84
                                if att_1.name == "Sphinx_Question_Myc_Wrong2":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 117
                                        if Random_Myc_Name == 2:
                                                att_1.value = 117
                                        if Random_Myc_Name == 0:
                                                att_1.value = 114
                                if att_1.name == "Sphinx_Question_Myc_Wrong3":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 110
                                        if Random_Myc_Name == 2:
                                                att_1.value = 115
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                if att_1.name == "Sphinx_Question_Myc_Wrong4":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 45
                                        if Random_Myc_Name == 2:
                                                att_1.value = 104
                                        if Random_Myc_Name == 0:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Wrong5":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 71
                                        if Random_Myc_Name == 2:
                                                att_1.value = 101
                                        if Random_Myc_Name == 0:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Wrong6":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 117
                                        if Random_Myc_Name == 2:
                                                att_1.value = 121
                                        if Random_Myc_Name == 0:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Myc_Wrong7":
                                        if Random_Myc_Name == 1:
                                                att_1.value = 121
                                        if Random_Myc_Name == 2:
                                                att_1.value = 101
                                        if Random_Myc_Name == 0:
                                                att_1.value = 101

                                if att_1.name == "Sphinx_Question_Myc_Wrong2_1":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 70
                                        if Random_Myc_Name == 0:
                                                att_1.value = 77
                                        if Random_Myc_Name == 1:
                                                att_1.value = 84
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_2":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 117
                                        if Random_Myc_Name == 0:
                                                att_1.value = 117
                                        if Random_Myc_Name == 1:
                                                att_1.value = 114
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_3":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 110
                                        if Random_Myc_Name == 0:
                                                att_1.value = 115
                                        if Random_Myc_Name == 1:
                                                att_1.value = 117
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_4":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 45
                                        if Random_Myc_Name == 0:
                                                att_1.value = 104
                                        if Random_Myc_Name == 1:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_5":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 71
                                        if Random_Myc_Name == 0:
                                                att_1.value = 101
                                        if Random_Myc_Name == 1:
                                                att_1.value = 102
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_6":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 117
                                        if Random_Myc_Name == 0:
                                                att_1.value = 121
                                        if Random_Myc_Name == 1:
                                                att_1.value = 108
                                if att_1.name == "Sphinx_Question_Myc_Wrong2_7":
                                        if Random_Myc_Name == 2:
                                                att_1.value = 121
                                        if Random_Myc_Name == 0:
                                                att_1.value = 101
                                        if Random_Myc_Name == 1:
                                                att_1.value = 101

                                if att_1.name == "Sphinx_Question_Queen_Right_1":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 76
                                        if Random_Elf_Name == 1:
                                                att_1.value = 75
                                        if Random_Elf_Name == 2:
                                                att_1.value = 77
                                if att_1.name == "Sphinx_Question_Queen_Right_2":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 97
                                        if Random_Elf_Name == 1:
                                                att_1.value = 105
                                        if Random_Elf_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Right_3":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 121
                                        if Random_Elf_Name == 1:
                                                att_1.value = 114
                                        if Random_Elf_Name == 2:
                                                att_1.value = 109
                                if att_1.name == "Sphinx_Question_Queen_Right_4":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 108
                                        if Random_Elf_Name == 1:
                                                att_1.value = 97
                                        if Random_Elf_Name == 2:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Right_5":
                                        if Random_Elf_Name == 0:
                                                att_1.value = 97
                                        if Random_Elf_Name == 1:
                                                att_1.value = 32
                                        if Random_Elf_Name == 2:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Queen_Wrong1_1":
                                        if Random_Elf_Name == 1:
                                                att_1.value = 76
                                        if Random_Elf_Name == 2:
                                                att_1.value = 75
                                        if Random_Elf_Name == 0:
                                                att_1.value = 77
                                if att_1.name == "Sphinx_Question_Queen_Wrong1_2":
                                        if Random_Elf_Name == 1:
                                                att_1.value = 97
                                        if Random_Elf_Name == 2:
                                                att_1.value = 105
                                        if Random_Elf_Name == 0:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Wrong1_3":
                                        if Random_Elf_Name == 1:
                                                att_1.value = 121
                                        if Random_Elf_Name == 2:
                                                att_1.value = 114
                                        if Random_Elf_Name == 0:
                                                att_1.value = 109
                                if att_1.name == "Sphinx_Question_Queen_Wrong1_4":
                                        if Random_Elf_Name == 1:
                                                att_1.value = 108
                                        if Random_Elf_Name == 2:
                                                att_1.value = 97
                                        if Random_Elf_Name == 0:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Wrong1_5":
                                        if Random_Elf_Name == 1:
                                                att_1.value = 97
                                        if Random_Elf_Name == 2:
                                                att_1.value = 32
                                        if Random_Elf_Name == 0:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Queen_Wrong2_1":
                                        if Random_Elf_Name == 2:
                                                att_1.value = 76
                                        if Random_Elf_Name == 0:
                                                att_1.value = 75
                                        if Random_Elf_Name == 1:
                                                att_1.value = 77
                                if att_1.name == "Sphinx_Question_Queen_Wrong2_2":
                                        if Random_Elf_Name == 2:
                                                att_1.value = 97
                                        if Random_Elf_Name == 0:
                                                att_1.value = 105
                                        if Random_Elf_Name == 1:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Wrong2_3":
                                        if Random_Elf_Name == 2:
                                                att_1.value = 121
                                        if Random_Elf_Name == 0:
                                                att_1.value = 114
                                        if Random_Elf_Name == 1:
                                                att_1.value = 109
                                if att_1.name == "Sphinx_Question_Queen_Wrong2_4":
                                        if Random_Elf_Name == 2:
                                                att_1.value = 108
                                        if Random_Elf_Name == 0:
                                                att_1.value = 97
                                        if Random_Elf_Name == 1:
                                                att_1.value = 105
                                if att_1.name == "Sphinx_Question_Queen_Wrong2_5":
                                        if Random_Elf_Name == 2:
                                                att_1.value = 97
                                        if Random_Elf_Name == 0:
                                                att_1.value = 32
                                        if Random_Elf_Name == 1:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Key_Right_1":
                                        if Random_Key_Name == 0:
                                                att_1.value = 83
                                        if Random_Key_Name == 1:
                                                att_1.value = 83
                                        if Random_Key_Name == 2:
                                                att_1.value = 82
                                if att_1.name == "Sphinx_Question_Key_Right_2":
                                        if Random_Key_Name == 0:
                                                att_1.value = 117
                                        if Random_Key_Name == 1:
                                                att_1.value = 111
                                        if Random_Key_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Key_Right_3":
                                        if Random_Key_Name == 0:
                                                att_1.value = 110
                                        if Random_Key_Name == 1:
                                                att_1.value = 108
                                        if Random_Key_Name == 2:
                                                att_1.value = 100
                                if att_1.name == "Sphinx_Question_Key_Right_4":
                                        if Random_Key_Name == 0:
                                                att_1.value = 45
                                        if Random_Key_Name == 1:
                                                att_1.value = 45
                                        if Random_Key_Name == 2:
                                                att_1.value = 45
                                if att_1.name == "Sphinx_Question_Key_Right_5":
                                        if Random_Key_Name == 0:
                                                att_1.value = 75
                                        if Random_Key_Name == 1:
                                                att_1.value = 75
                                        if Random_Key_Name == 2:
                                                att_1.value = 75
                                if att_1.name == "Sphinx_Question_Key_Right_6":
                                        if Random_Key_Name == 0:
                                                att_1.value = 101
                                        if Random_Key_Name == 1:
                                                att_1.value = 101
                                        if Random_Key_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Key_Right_7":
                                        if Random_Key_Name == 0:
                                                att_1.value = 121
                                        if Random_Key_Name == 1:
                                                att_1.value = 121
                                        if Random_Key_Name == 2:
                                                att_1.value = 121

                                if att_1.name == "Sphinx_Question_Key_Wrong1_1":
                                        if Random_Key_Name == 0:
                                                att_1.value = 83
                                        if Random_Key_Name == 1:
                                                att_1.value = 82
                                        if Random_Key_Name == 2:
                                                att_1.value = 83
                                if att_1.name == "Sphinx_Question_Key_Wrong1_2":
                                        if Random_Key_Name == 0:
                                                att_1.value = 111
                                        if Random_Key_Name == 1:
                                                att_1.value = 101 
                                        if Random_Key_Name == 2:
                                                att_1.value = 117 
                                if att_1.name == "Sphinx_Question_Key_Wrong1_3":
                                        if Random_Key_Name == 0:
                                                att_1.value = 108
                                        if Random_Key_Name == 1:
                                                att_1.value = 100 
                                        if Random_Key_Name == 2:
                                                att_1.value = 110 
                                if att_1.name == "Sphinx_Question_Key_Wrong1_4":
                                        if Random_Key_Name == 0:
                                                att_1.value = 45
                                        if Random_Key_Name == 1:
                                                att_1.value = 45
                                        if Random_Key_Name == 2:
                                                att_1.value = 45
                                if att_1.name == "Sphinx_Question_Key_Wrong1_5":
                                        if Random_Key_Name == 0:
                                                att_1.value = 75
                                        if Random_Key_Name == 1:
                                                att_1.value = 75
                                        if Random_Key_Name == 2:
                                                att_1.value = 75
                                if att_1.name == "Sphinx_Question_Key_Wrong1_6":
                                        if Random_Key_Name == 0:
                                                att_1.value = 101
                                        if Random_Key_Name == 1:
                                                att_1.value = 101
                                        if Random_Key_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Key_Wrong1_7":
                                        if Random_Key_Name == 0:
                                                att_1.value = 121
                                        if Random_Key_Name == 1:
                                                att_1.value = 121
                                        if Random_Key_Name == 2:
                                                att_1.value = 121
                                if att_1.name == "Sphinx_Question_Key_Wrong1_8":
                                        if Random_Key_Name == 0:
                                                att_1.value = 32
                                        if Random_Key_Name == 1:
                                                att_1.value = 32
                                        if Random_Key_Name == 2:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Key_Wrong2_1":
                                        if Random_Key_Name == 0:
                                                att_1.value = 82
                                        if Random_Key_Name == 1:
                                                att_1.value = 83
                                        if Random_Key_Name == 2:
                                                att_1.value = 83
                                if att_1.name == "Sphinx_Question_Key_Wrong2_2":
                                        if Random_Key_Name == 0:
                                                att_1.value = 101
                                        if Random_Key_Name == 1:
                                                att_1.value = 117  
                                        if Random_Key_Name == 2:
                                                att_1.value = 111  
                                if att_1.name == "Sphinx_Question_Key_Wrong2_3":
                                        if Random_Key_Name == 0:
                                                att_1.value = 100
                                        if Random_Key_Name == 1:
                                                att_1.value = 110  
                                        if Random_Key_Name == 2:
                                                att_1.value = 108  
                                if att_1.name == "Sphinx_Question_Key_Wrong2_4":
                                        if Random_Key_Name == 0:
                                                att_1.value = 45
                                        if Random_Key_Name == 1:
                                                att_1.value = 45
                                        if Random_Key_Name == 2:
                                                att_1.value = 45
                                if att_1.name == "Sphinx_Question_Key_Wrong2_5":
                                        if Random_Key_Name == 0:
                                                att_1.value = 75
                                        if Random_Key_Name == 1:
                                                att_1.value = 75
                                        if Random_Key_Name == 2:
                                                att_1.value = 75
                                if att_1.name == "Sphinx_Question_Key_Wrong2_6":
                                        if Random_Key_Name == 0:
                                                att_1.value = 101
                                        if Random_Key_Name == 1:
                                                att_1.value = 101
                                        if Random_Key_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Key_Wrong2_7":
                                        if Random_Key_Name == 0:
                                                att_1.value = 121
                                        if Random_Key_Name == 1:
                                                att_1.value = 121
                                        if Random_Key_Name == 2:
                                                att_1.value = 121
                                if att_1.name == "Sphinx_Question_Key_Wrong2_8":
                                        if Random_Key_Name == 0:
                                                att_1.value = 32
                                        if Random_Key_Name == 1:
                                                att_1.value = 32
                                        if Random_Key_Name == 2:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Five_Boots_Right_1":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 79
                                        if Random_Boot_Name == 1:
                                                att_1.value = 83
                                        if Random_Boot_Name == 2:
                                                att_1.value = 72
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_2":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 97
                                        if Random_Boot_Name == 1:
                                                att_1.value = 110
                                        if Random_Boot_Name == 2:
                                                att_1.value = 97
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_3":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 97
                                        if Random_Boot_Name == 2:
                                                att_1.value = 118
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_4":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 105
                                        if Random_Boot_Name == 1:
                                                att_1.value = 107
                                        if Random_Boot_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_5":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 101
                                        if Random_Boot_Name == 2:
                                                att_1.value = 110
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_6":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 32
                                        if Random_Boot_Name == 1:
                                                att_1.value = 32
                                        if Random_Boot_Name == 2:
                                                att_1.value = 32
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_7":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 66
                                        if Random_Boot_Name == 1:
                                                att_1.value = 66
                                        if Random_Boot_Name == 2:
                                                att_1.value = 66
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_8":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_9":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_10":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 116
                                        if Random_Boot_Name == 1:
                                                att_1.value = 116
                                        if Random_Boot_Name == 2:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Five_Boots_Right_11":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 115
                                        if Random_Boot_Name == 2:
                                                att_1.value = 115

                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_1":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 83
                                        if Random_Boot_Name == 1:
                                                att_1.value = 72 
                                        if Random_Boot_Name == 2:
                                                att_1.value = 79 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_2":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 110
                                        if Random_Boot_Name == 1:
                                                att_1.value = 97
                                        if Random_Boot_Name == 2:
                                                att_1.value = 97
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_3":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 97
                                        if Random_Boot_Name == 1:
                                                att_1.value = 118 
                                        if Random_Boot_Name == 2:
                                                att_1.value = 115 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_4":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 107
                                        if Random_Boot_Name == 1:
                                                att_1.value = 101 
                                        if Random_Boot_Name == 2:
                                                att_1.value = 105 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_5":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 101
                                        if Random_Boot_Name == 1:
                                                att_1.value = 110 
                                        if Random_Boot_Name == 2:
                                                att_1.value = 115 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_6":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 32
                                        if Random_Boot_Name == 1:
                                                att_1.value = 32
                                        if Random_Boot_Name == 2:
                                                att_1.value = 32
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_7":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 66
                                        if Random_Boot_Name == 1:
                                                att_1.value = 66
                                        if Random_Boot_Name == 2:
                                                att_1.value = 66
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_8":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_9":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_10":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 116
                                        if Random_Boot_Name == 1:
                                                att_1.value = 116
                                        if Random_Boot_Name == 2:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_11":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 115
                                        if Random_Boot_Name == 2:
                                                att_1.value = 115
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong1_11":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 32
                                        if Random_Boot_Name == 1:
                                                att_1.value = 32
                                        if Random_Boot_Name == 2:
                                                att_1.value = 32

                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_1":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 72
                                        if Random_Boot_Name == 1:
                                                att_1.value = 79  
                                        if Random_Boot_Name == 2:
                                                att_1.value = 83 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_2":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 97
                                        if Random_Boot_Name == 1:
                                                att_1.value = 97
                                        if Random_Boot_Name == 2:
                                                att_1.value = 110
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_3":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 118
                                        if Random_Boot_Name == 1:
                                                att_1.value = 115  
                                        if Random_Boot_Name == 2:
                                                att_1.value = 97
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_4":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 101
                                        if Random_Boot_Name == 1:
                                                att_1.value = 105  
                                        if Random_Boot_Name == 2:
                                                att_1.value = 107 
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_5":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 110
                                        if Random_Boot_Name == 1:
                                                att_1.value = 115  
                                        if Random_Boot_Name == 2:
                                                att_1.value = 101
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_6":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 32
                                        if Random_Boot_Name == 1:
                                                att_1.value = 32
                                        if Random_Boot_Name == 2:
                                                att_1.value = 32
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_7":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 66
                                        if Random_Boot_Name == 1:
                                                att_1.value = 66
                                        if Random_Boot_Name == 2:
                                                att_1.value = 66
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_8":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_9":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 111
                                        if Random_Boot_Name == 1:
                                                att_1.value = 111
                                        if Random_Boot_Name == 2:
                                                att_1.value = 111
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_10":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 116
                                        if Random_Boot_Name == 1:
                                                att_1.value = 116
                                        if Random_Boot_Name == 2:
                                                att_1.value = 116
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_11":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 115
                                        if Random_Boot_Name == 1:
                                                att_1.value = 115
                                        if Random_Boot_Name == 2:
                                                att_1.value = 115
                                if att_1.name == "Sphinx_Question_Five_Boots_Wrong2_12":
                                        if Random_Boot_Name == 0:
                                                att_1.value = 32
                                        if Random_Boot_Name == 1:
                                                att_1.value = 32
                                        if Random_Boot_Name == 2:
                                                att_1.value = 32
                                


                                

                                
                        for att in Attributes:
                                if att.name == "Sphinx_Question_One_Correct":
                                        att.value = random.choice(Sphinx_Question_One_Possible)
                                if att.name == "Sphinx_Question_Two_Correct":
                                        att.value = random.choice(Sphinx_Question_Two_Possible)
                                if att.name == "Sphinx_Question_Three_Wrong":
                                        att.value = random.choice(Sphinx_Question_Three_Possible)
                                if att.name == "Sphinx_Question_Four_Wrong_1":
                                        Random_Price = random.choice(Charmstone_Price)
                                        att.value = att.value+Random_Price                                       
                                        Charmstone_Price.remove(Random_Price)
                                if att.name == "Sphinx_Question_Four_Wrong_2":
                                        Random_Price = random.choice(Charmstone_Price)
                                        att.value = att.value+Random_Price                                       
                                        Charmstone_Price.remove(Random_Price)
                                
                                        
                                Shift_Up = ["Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5","Heart_Chest","bat_reward","Elixer_Chests",
                                              "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6",
                                              "Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money",
                                              "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Big_Fish_1","Big_Fish_2","Big_Fish_3","Big_Fish_4",
                                              "Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return",                              
                                              "Full_Health_1","Quake","Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1",
                                              "Big_Bear2","Big_Bear3","Big_Bear4",                                            
                                              "Old_Axe","Shield_Magic_Chest","Sun_Key","Moon_Key","Big_Mummy_1","Big_Mummy_2","Big_Mummy_3","Big_Mummy_4",
                                              "Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid",
                                              "Pygmy_Shield","Power","Fire_Urn","Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4",
                                              "Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7","Pyramid_Item_8","Charmstone_Chest",
                                              "Legend_Boots","Legend_Shield","Legend_Armor"
                                            ]
                                flag = any (x == att.name for x in Shift_Up)
                                if flag:
                                        att.value = att.value+128
                                if att.value > 200:
                                        att.value = att.value - 256
                                for addressTuple in att.addresses:
                                        address, fileNum = addressTuple
                                        if fileNum-1 == i:
                                                writeToAddress(file, address, att.value, att.number_of_bytes, att.is_little_endian)
                        file.close()
                        print("Succesfully generated ROM with seed "+seedString)
                        # return (True, "")
                except:
                        file.close()
                        success = False
                        break
        if not success:
                print("Something went wrong. Deleting generated ROMs.")
                for newRom in allNewRoms:
                        remove(newRom)
                return (False, "At least one ROM failed to generate.")
                generateRom
        return (True, "")

# Generate a text log containing the Attribute values.
def generateTextLog():
        global sourceRoms
        global seedString

        if len(Rom_Name) > 1:
                start = "Log"
        else:
                start = path.splitext(path.basename(sourceRoms[0].get()))[0]
        newLog = path.join(outputFolder, start+"-"+seedString+".txt")
        file = open(newLog, "w")
        file.writelines(Program_Name+"\nSeed: "+seedString+"\n\nValues:\n")
        maxNameLen = max([len(att.name) for att in Attributes])
        maxIntLen = max([len(str(att.value)) for att in Attributes])
        maxHexLen = max([len(str(hex(att.value))) for att in Attributes])-2
        
        for att in Attributes:
                nameStr = att.name.ljust(maxNameLen)
                intStr = str(att.value).rjust(maxIntLen)
                hexStr = "[0x"+str(hex(att.value))[2:].rjust(maxHexLen, "0").upper()+"]"
                Text_String = ""
                Chest = ["Myconid_1","Myconid_2","Myconid_3","Myconid_4","Myconid_5","Heart_Chest","bat_reward","Elixer_Chests",
                                              "Hard_Shield","Trident_1","Trident_2","Trident_3","Trident_4","Trident_5","Trident_6",
                                              "Alsedo_Left_Money","Alsedo_Right_Money","Alsedo_Mid_Money","Poseidon_Money","Big_Fish_1",
                                              "Pygmy_Armor","Pygmy_Sword","Thunder","Amulet","Full_Health_1","Quake",
                                              "Oasis_1","Oasis_2","Oasis_3","Oasis_4","Oasis_5","Oasis_6","Oasis_7","Oasis_8","Return",
                                              "Pygmy_Boots","Blue_Gem","Gold_Gem","Big_Yeti","Left_Yeti","Right_Yeti","Big_Bear1",
                                              "Old_Axe","Shield_Magic_Chest","Sun_Key","Moon_Key","Big_Mummy_1",
                                              "Star_Key_1","Star_Key_2","Star_Key_3","Star_Key_4","Star_Key_5","Secret_Pyramid",
                                              "Pygmy_Shield","Power","Fire_Urn","Pyramid_Item_1","Pyramid_Item_2","Pyramid_Item_3","Pyramid_Item_4",
                                              "Pyramid_Item_5","Pyramid_Item_6","Pyramid_Item_7","Pyramid_Item_8","Charmstone_Chest",
                                              "Legend_Boots","Legend_Shield","Legend_Armor"]
                flag = any (x == att.name for x in Chest)
                if flag:
                        if att.value == 0:
                                Text_String = "Small Coin 1"
                        if att.value == 2:
                                Text_String = "Small Coin 2"
                        if att.value == 4:
                                Text_String = "Small Coin 3"
                        if att.value == 6:
                                Text_String = "Large Coin 1"
                        if att.value == 8:
                                Text_String = "Large Coin 2"
                        if att.value == 10:
                                Text_String = "Large Coin 3"
                        if att.value == 12:
                                Text_String = "Small Bag 1"
                        if att.value == 14:
                                Text_String = "Small Bag 2"
                        if att.value == 16:
                                Text_String = "Small Bag 3"
                        if att.value == 18:
                                Text_String = "Large Bag 1"
                        if att.value == 20:
                                Text_String = "Large Bag 2"
                        if att.value == 22:
                                Text_String = "Large Bag 3"                                
                        if att.value == 24 or att.value == 26 or att.value == 28:
                                Text_String = "Refillable"
                        if att.value == 128:
                                Text_String = "Legend Sword"
                        if att.value == 129:
                                Text_String = "Excalibur"
                        if att.value == 130:
                                Text_String = "Knight Sword"
                        if att.value == 131:
                                Text_String = "Gradius"
                        if att.value == 132:
                                Text_String = "Battle Spear"
                        if att.value == 133:
                                Text_String = "Trident"
                        if att.value == 134:
                                Text_String = "Small Spear"
                        if att.value == 135:
                                Text_String = "Pygmy Sword"

                        if att.value == 136:
                                Text_String = "Legend Armor"
                        if att.value == 137:
                                Text_String = "Flame Armor"
                        if att.value == 138:
                                Text_String = "Knight Armor"
                        if att.value == 139:
                                Text_String = "Steel Armor"
                        if att.value == 140:
                                Text_String = "Hard Armor"
                        if att.value == 141:
                                Text_String = "Chain Mail"
                        if att.value == 142:
                                Text_String = "Leather Armor"
                        if att.value == 143:
                                Text_String = "Pygmy Armor"

                        if att.value == 144:
                                Text_String = "Legend Shield"
                        if att.value == 145:
                                Text_String = "Flame Shield"
                        if att.value == 146:
                                Text_String = "Knight Shield"
                        if att.value == 147:
                                Text_String = "Steel Shield"
                        if att.value == 148:
                                Text_String = "Hard Shield"
                        if att.value == 149:
                                Text_String = "Shell Shield"
                        if att.value == 150:
                                Text_String = "Wood Shield"
                        if att.value == 151:
                                Text_String = "Pygmy Shield"

                        if att.value == 152:
                                Text_String = "Legend Boots"
                        if att.value == 153:
                                Text_String = "Ceramic Boots"
                        if att.value == 154:
                                Text_String = "Oasis Boots"
                        if att.value == 155:
                                Text_String = "Marine Boots"
                        if att.value == 156:
                                Text_String = "Ladder Boots"
                        if att.value == 157:
                                Text_String = "Leather Boots"
                        if att.value == 158:
                                Text_String = "Cloth Boots"
                        if att.value == 159:
                                Text_String = "Pygmy Boots"

                        if att.value == 160:
                                Text_String = "Firestorm"
                        if att.value == 161:
                                Text_String = "Quake"
                        if att.value == 162:
                                Text_String = "Thunder"
                        if att.value == 163:
                                Text_String = "Power"
                        if att.value == 164:
                                Text_String = "Shield Magic"
                        if att.value == 165:
                                Text_String = "Return"

                        if att.value == 168:
                                Text_String = "Ocarina"
                        if att.value == 169:
                                Text_String = "Charmstone"
                        if att.value == 170:
                                Text_String = "Elixer"
                        if att.value == 171:
                                Text_String = "Medicine"
                        if att.value == 172:
                                Text_String = "Potion"
                        if att.value == 173:
                                Text_String = "Holywater"
                        if att.value == 174:
                                Text_String = "Hi-Potion"

                        if att.value == 177:
                                Text_String = "Lamp"
                        if att.value == 178:
                                Text_String = "Amulet"
                        if att.value == 179:
                                Text_String = "Sun-Key"
                        if att.value == 180:
                                Text_String = "Moon-Key"
                        if att.value == 181:
                                Text_String = "Star-Key"
                        if att.value == 182:
                                Text_String = "Gold-Gem"
                        if att.value == 183:
                                Text_String = "Blue-Gem"
                        if att.value == 184:
                                Text_String = "Old Axe"
                        if att.value == 185:
                                Text_String = "Fire-Urn"
                        if att.value == 186:
                                Text_String = "Bracelet"
                        if att.value == 187:
                                Text_String = "Jet-Pack"

                        if att.value == 192:
                                Text_String = "Heart"
                        
                Shop = ["leather_boots","medicine","small_spear","chain_mail","wood_shield","Knight_Sword","Hard_Armor","Charmstone_Purchase",
                        "Potion","Ladder_Boots","excalibur","steel_shield","Marine_Boots","Shield_Magic_Shop","Shell_Shield","Steel_Armor","Hint_Lady",
                        "Ceramic_Boots","Battle_Spear","Knight_Armor","Knight_Shield","Holy_Water","Flame_Shield","Flame_Armor","Hi_Potion",
                        "Elixer_Shop","elder_elixer","elder_firestorm","Legend_Sword","Ocarina_Reward",
                        'Charm_Guy_1','Charm_Guy_2','Charm_Guy_3','Charm_Guy_4','Charm_Guy_5',"Bracelet_Item","Sphinx_Bonus_Item"]
                flag2 = any (x == att.name for x in Shop)
                if flag2:
                        if att.value == 0:
                                Text_String = "Legend Sword"
                        if att.value == 1:
                                Text_String = "Excalibur"
                        if att.value == 2:
                                Text_String = "Knight Sword"
                        if att.value == 3:
                                Text_String = "Gradius"
                        if att.value == 4:
                                Text_String = "Battle Spear"
                        if att.value == 5:
                                Text_String = "Trident"
                        if att.value == 6:
                                Text_String = "Small Spear"
                        if att.value == 7:
                                Text_String = "Pygmy Sword"

                        if att.value == 8:
                                Text_String = "Legend Armor"
                        if att.value == 9:
                                Text_String = "Flame Armor"
                        if att.value == 10:
                                Text_String = "Knight Armor"
                        if att.value == 11:
                                Text_String = "Steel Armor"
                        if att.value == 12:
                                Text_String = "Hard Armor"
                        if att.value == 13:
                                Text_String = "Chain Mail"
                        if att.value == 14:
                                Text_String = "Leather Armor"
                        if att.value == 15:
                                Text_String = "Pygmy Armor"

                        if att.value == 16:
                                Text_String = "Legend Shield"
                        if att.value == 17:
                                Text_String = "Flame Shield"
                        if att.value == 18:
                                Text_String = "Knight Shield"
                        if att.value == 19:
                                Text_String = "Steel Shield"
                        if att.value == 20:
                                Text_String = "Hard Shield"
                        if att.value == 21:
                                Text_String = "Shell Shield"
                        if att.value == 22:
                                Text_String = "Wood Shield"
                        if att.value == 23:
                                Text_String = "Pygmy Shield"

                        if att.value == 24:
                                Text_String = "Legend Boots"
                        if att.value == 25:
                                Text_String = "Ceramic Boots"
                        if att.value == 26:
                                Text_String = "Oasis Boots"
                        if att.value == 27:
                                Text_String = "Marine Boots"
                        if att.value == 28:
                                Text_String = "Ladder Boots"
                        if att.value == 29:
                                Text_String = "Leather Boots"
                        if att.value == 30:
                                Text_String = "Cloth Boots"
                        if att.value == 31:
                                Text_String = "Pygmy Boots"

                        if att.value == 32:
                                Text_String = "Firestorm"
                        if att.value == 33:
                                Text_String = "Quake"
                        if att.value == 34:
                                Text_String = "Thunder"
                        if att.value == 35:
                                Text_String = "Power"
                        if att.value == 36:
                                Text_String = "Shield Magic"
                        if att.value == 37:
                                Text_String = "Return"

                        if att.value == 40:
                                Text_String = "Ocarina"
                        if att.value == 41:
                                Text_String = "Charmstone"
                        if att.value == 42:
                                Text_String = "Elixer"
                        if att.value == 43:
                                Text_String = "Medicine"
                        if att.value == 44:
                                Text_String = "Potion"
                        if att.value == 45:
                                Text_String = "Holywater"
                        if att.value == 46:
                                Text_String = "Hi-Potion"

                        if att.value == 49:
                                Text_String = "Lamp"
                        if att.value == 50:
                                Text_String = "Amulet"
                        if att.value == 51:
                                Text_String = "Sun-Key"
                        if att.value == 52:
                                Text_String = "Moon-Key"
                        if att.value == 53:
                                Text_String = "Star-Key"
                        if att.value == 54:
                                Text_String = "Gold-Gem"
                        if att.value == 55:
                                Text_String = "Blue-Gem"
                        if att.value == 56:
                                Text_String = "Old Axe"
                        if att.value == 57:
                                Text_String = "Fire-Urn"
                        if att.value == 58:
                                Text_String = "Bracelet"
                        if att.value == 59:
                                Text_String = "Jet-Pack"
                                
                Initial_Weapon = ["Init_Weapon"]
                flag3 = any (x == att.name for x in Initial_Weapon)
                if flag3:
                        if att.value == 2:
                                Text_String = "Excalibur"
                                
                        if att.value == 4:
                                Text_String = "Knight Sword"
                        if att.value == 6:
                                Text_String = "Excalibur // Knight Sword"
                                
                        if att.value == 8:
                                Text_String = "Gradius"
                        if att.value == 10:
                                Text_String = "Excalibur // Gradius"
                        if att.value == 12:
                                Text_String = "Knight Sword // Gradius"
                        if att.value == 14:
                                Text_String = "Excalibur // Knight Sword // Gradius"
                                
                        if att.value == 16:
                                Text_String = "Battle Spear"
                        if att.value == 18:
                                Text_String = "Battle Spear // Excalibur"
                        if att.value == 20:
                                Text_String = "Battle Spear // Knight Sword"
                        if att.value == 22:
                                Text_String = "Battle Spear // Excalibur // Knight Sword"
                        if att.value == 24:
                                Text_String = "Battle Spear // Gradius"
                        if att.value == 26:
                                Text_String = "Battle Spear // Excalibur // Gradius"
                        if att.value == 28:
                                Text_String = "Battle Spear // Knight Sword // Gradius"
                        if att.value == 30:
                                Text_String = "Battle Spear // Excalibur // Knight Sword // Gradius"

                        if att.value == 64:
                                Text_String = "Small Spear"
                        if att.value == 66:
                                Text_String = "Excalibur // Small Spear"
                                
                        if att.value == 68:
                                Text_String = "Knight Sword // Small Spear"
                        if att.value == 70:
                                Text_String = "Excalibur // Knight Sword // Small Spear"
                                
                        if att.value == 72:
                                Text_String = "Small Spear // Gradius"
                        if att.value == 74:
                                Text_String = "Excalibur // Small Spear // Gradius"
                        if att.value == 76:
                                Text_String = "Knight Sword // Small Spear // Gradius"
                        if att.value == 78:
                                Text_String = "Excalibur // Knight Sword // Small Spear // Gradius"
                                
                        if att.value == 80:
                                Text_String = "Battle Spear // Small Spear"
                        if att.value == 82:
                                Text_String = "Battle Spear // Excalibur // Small Spear"
                        if att.value == 84:
                                Text_String = "Battle Spear // Knight Sword // Small Spear"
                        if att.value == 86:
                                Text_String = "Battle Spear // Excalibur // Knight Sword // Small Spear"
                        if att.value == 88:
                                Text_String = "Battle Spear // Small Spear // Gradius"
                        if att.value == 90:
                                Text_String = "Battle Spear // Excalibur // Small Spear // Gradius"
                        if att.value == 92:
                                Text_String = "Battle Spear // Knight Sword // Small Spear // Gradius"
                        if att.value == 94:
                                Text_String = "Battle Spear // Excalibur // Knight Sword // Small Spear // Gradius"

                Initial_Boots = ["Init_Boots"]
                flag4 = any (x == att.name for x in Initial_Boots)
                if flag4:
                                
                        if att.value == 16:
                                Text_String = "Ladder Boots"                                
                        if att.value == 32:
                                Text_String = "Leather Boots"                                
                        if att.value == 48:
                                Text_String = "Ladder Boots // Leather Boots"
                        if att.value == 64:
                                Text_String = "Cloth Boots"
                        if att.value == 80:
                                Text_String = "Ladder Boots // Cloth Boots"
                        if att.value == 96:
                                Text_String = "Leather Boots // Cloth Boots"
                        if att.value == 112:
                                Text_String = "Ladder Boots // Leather Boots // Cloths Boots"

                Initial_Armor = ["Init_Armor"]
                flag5 = any (x == att.name for x in Initial_Armor)
                if flag5:
                        if att.value == 2:
                                Text_String = "Flame Armor"
                        if att.value == 4:
                                Text_String = "Knight Armor"
                        if att.value == 6:
                                Text_String = "Flame Armor // Knight Armor"
                        if att.value == 8:
                                Text_String = "Steel Armor"
                        if att.value == 10:
                                Text_String = "Flame Armor // Steel Armor"
                        if att.value == 12:
                                Text_String = "Knight Armor // Steel Armor"
                        if att.value == 14:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor"
                        if att.value == 16:
                                Text_String = "Hard Armor"
                        if att.value == 18:
                                Text_String = "Flame Armor // Hard Armor"
                        if att.value == 20:
                                Text_String = "Knight Armor// Hard Armor"
                        if att.value == 22:
                                Text_String = "Flame Armor // Knight Armor// Hard Armor"
                        if att.value == 24:
                                Text_String = "Steel Armor// Hard Armor"
                        if att.value == 26:
                                Text_String = "Flame Armor // Steel Armor// Hard Armor"
                        if att.value == 28:
                                Text_String = "Knight Armor // Steel Armor// Hard Armor"
                        if att.value == 30:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor// Hard Armor"
                        if att.value == 32:
                                Text_String = "Chain Armor"
                        if att.value == 34:
                                Text_String = "Flame Armor // Chain Armor"
                        if att.value == 36:
                                Text_String = "Knight Armor // Chain Armor"
                        if att.value == 38:
                                Text_String = "Flame Armor // Knight Armor // Chain Armor"
                        if att.value == 40:
                                Text_String = "Steel Armo // Chain Armorr"
                        if att.value == 42:
                                Text_String = "Flame Armor // Steel Armor // Chain Armor"
                        if att.value == 44:
                                Text_String = "Knight Armor // Steel Armor // Chain Armor"
                        if att.value == 46:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor // Chain Armor"
                        if att.value == 48:
                                Text_String = "Hard Armor // Chain Armor"
                        if att.value == 50:
                                Text_String = "Flame Armor // Hard Armor // Chain Armor"
                        if att.value == 52:
                                Text_String = "Knight Armor// Hard Armor // Chain Armor"
                        if att.value == 54:
                                Text_String = "Flame Armor // Knight Armor// Hard Armor // Chain Armor"
                        if att.value == 56:
                                Text_String = "Steel Armor// Hard Armo // Chain Armorr"
                        if att.value == 58:
                                Text_String = "Flame Armor // Steel Armor// Hard Armor // Chain Armor"
                        if att.value == 60:
                                Text_String = "Knight Armor // Steel Armor// Hard Armor // Chain Armor"
                        if att.value == 62:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor// Hard Armor // Chain Armor"
                        if att.value == 64:
                                Text_String = "Leather Armor"
                        if att.value == 66:
                                Text_String = "Flame Armor // Leather Armor"
                        if att.value == 68:
                                Text_String = "Knight Armor // Leather Armor"
                        if att.value == 70:
                                Text_String = "Flame Armor // Knight Armor // Leather Armor"
                        if att.value == 72:
                                Text_String = "Steel Armor // Leather Armor"
                        if att.value == 74:
                                Text_String = "Flame Armor // Steel Armor // Leather Armor"
                        if att.value == 76:
                                Text_String = "Knight Armor // Steel Armor // Leather Armor"
                        if att.value == 78:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor // Leather Armor"
                        if att.value == 80:
                                Text_String = "Hard Armor // Leather Armor"
                        if att.value == 82:
                                Text_String = "Flame Armor // Hard Armor // Leather Armor"
                        if att.value == 84:
                                Text_String = "Knight Armor// Hard Armor // Leather Armor"
                        if att.value == 86:
                                Text_String = "Flame Armor // Knight Armor// Hard Armor // Leather Armor"
                        if att.value == 88:
                                Text_String = "Steel Armor// Hard Armor // Leather Armor"
                        if att.value == 90:
                                Text_String = "Flame Armor // Steel Armor// Hard Armor // Leather Armor"
                        if att.value == 92:
                                Text_String = "Knight Armor // Steel Armor// Hard Armor // Leather Armor"
                        if att.value == 94:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor// Hard Armor // Leather Armor"
                        if att.value == 96:
                                Text_String = "Chain Armor // Leather Armor"
                        if att.value == 98:
                                Text_String = "Flame Armor // Chain Armor // Leather Armor"
                        if att.value == 100:
                                Text_String = "Knight Armor // Chain Armor // Leather Armor"
                        if att.value == 102:
                                Text_String = "Flame Armor // Knight Armor // Chain Armor // Leather Armor"
                        if att.value == 104:
                                Text_String = "Steel Armo // Chain Armorr // Leather Armor"
                        if att.value == 106:
                                Text_String = "Flame Armor // Steel Armor // Chain Armor // Leather Armor"
                        if att.value == 108:
                                Text_String = "Knight Armor // Steel Armor // Chain Armor // Leather Armor"
                        if att.value == 110:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor // Chain Armor // Leather Armor"
                        if att.value == 112:
                                Text_String = "Hard Armor // Chain Armor // Leather Armor"
                        if att.value == 114:
                                Text_String = "Flame Armor // Hard Armor // Chain Armor // Leather Armor"
                        if att.value == 116:
                                Text_String = "Knight Armor// Hard Armor // Chain Armo // Leather Armorr"
                        if att.value == 118:
                                Text_String = "Flame Armor // Knight Armor// Hard Armor // Chain Armor // Leather Armor"
                        if att.value == 120:
                                Text_String = "Steel Armor// Hard Armo // Chain Armor // Leather Armor"
                        if att.value == 122:
                                Text_String = "Flame Armor // Steel Armor// Hard Armor // Chain Armor // Leather Armor"
                        if att.value == 124:
                                Text_String = "Knight Armor // Steel Armor// Hard Armor // Chain Armor // Leather Armor"
                        if att.value == 126:
                                Text_String = "Flame Armor // Knight Armor // Steel Armor// Hard Armor // Chain Armor // Leather Armor"                        
                        
                        

                        
                file.writelines(nameStr+": "+intStr+" "+hexStr+" "+Text_String+"\n")
        file.close()

def shuffleAllAttributes():
        for att in Attributes:
                att.prepare()

def resetAttributesAndSeed(printAttributes=False):
        global Attributes
        global originalAttributes

        Attributes.sort(key=getAttributeNum)
        if printAttributes:
                maxNameLen = max([len(att.name) for att in Attributes])
                maxIntLen = max([len(str(att.value)) for att in Attributes])
                maxHexLen = max([len(str(hex(att.value))) for att in Attributes])-2
                for att in Attributes:
                        nameStr = att.name.ljust(maxNameLen)
                        intStr = str(att.value).rjust(maxIntLen)
                        hexStr = "[0x"+str(hex(att.value))[2:].rjust(maxHexLen, "0").upper()+"]"
                        print(nameStr+": "+intStr+" "+hexStr)
        Attributes = copy.copy(originalAttributes)
        random.seed(time())
        resetRuleCounter()

def getNumCombinations(rule):
        num = 1
        for att in rule.relatedAttributes:
                num *= len(att.possible_values)
        return num

def setNumAllCombinations():
        global numAllCombinations

        numAllCombinations = 1
        for att in Attributes:
                numAllCombinations *= len(att.possible_values)
        return numAllCombinations

def getFromListByName(arr, name):
        for a in arr:
                if a.name == name:
                        return a

def getAttributeNum(att):
        return att.attributeNum

def getShuffledAttributeNum(att):
        for i in range(len(Attributes)):
                if att is Attributes[i]:
                        return i

#######
# GUI #
#######

#! /usr/bin/env python
#  -*- coding: utf-8 -*-
#
# GUI module initially created by PAGE version 5.4
#  in conjunction with Tcl version 8.6
#       platform: Windows NT

def vp_start_gui():
        '''Starting point when module is the main routine.'''
        global val, w, root
        root = tk.Tk()
        # 1.7 seems to be default scaling
        # size = root.winfo_screenheight()
        # sizeRatio = 1080/1440
        # root.tk.call('tk', 'scaling', 2.0*sizeRatio)
        set_Tk_var()
        top = TopLevel(root)
        init(root, top)
        root.mainloop()

w = None
def create_TopLevel(rt, *args, **kwargs):
        '''Starting point when module is imported by another module.
           Correct form of call: 'create_TopLevel(root, *args, **kwargs)' .'''
        global w, w_win, root
        #rt = root
        root = rt
        w = tk.Toplevel (root)
        set_Tk_var()
        top = TopLevel (w)
        init(w, top, *args, **kwargs)
        return (w, top)

def destroy_TopLevel():
        global w
        w.destroy()
        w = None

class TopLevel:
        def __init__(self, top=None):
                global vMult, changeRomVal
                '''This class configures and populates the toplevel window.
                   top is the toplevel containing window.'''
                _bgcolor = '#d9d9d9'  # X11 color: 'gray85'
                _fgcolor = '#000000'  # X11 color: 'black'
                _compcolor = '#d9d9d9' # X11 color: 'gray85'
                _ana1color = '#d9d9d9' # X11 color: 'gray85'
                _ana2color = '#ececec' # Closest X11 color: 'gray92'
                self.style = ttk.Style()
                if sys.platform == "win32":
                        self.style.theme_use('winnative')
                self.style.configure('.',background=_bgcolor)
                self.style.configure('.',foreground=_fgcolor)
                self.style.configure('.',font="TkDefaultFont")
                self.style.map('.',background=
                        [('selected', _compcolor), ('active',_ana2color)])
                self.font = tkFont.Font(family='TkDefaultFont')
                self.fontHeight = self.font.metrics('linespace') / 500
                self.tooltip_font = "TkDefaultFont"

                self.top = top
                self.top.geometry(str(750)+"x"+str(450))
                self.top.minsize(750, 450)
                # self.top.maxsize(2000, 600)
                self.top.resizable(1, 1)
                self.top.title(Program_Name)
                self.top.configure(background="#d9d9d9")
                self.top.configure(highlightbackground="#d9d9d9")
                self.top.configure(highlightcolor="black")

                ## Menu Bar
                menubar = tk.Menu(self.top, bg=_bgcolor, fg=_fgcolor, tearoff=0)
                fileMenu = tk.Menu(menubar, tearoff=0)
                fileMenu.add_command(label="Load File...", command=self.setSourceRom)
                fileMenu.add_separator()
                fileMenu.add_command(label="Exit", command=root.quit)
                menubar.add_cascade(label="File", menu=fileMenu)
                self.top.config(menu=menubar)
                helpMenu = tk.Menu(menubar, tearoff=0)
                helpMenu.add_command(label="View Help...", command=self.showHelpPopup)
                helpMenu.add_separator()
                if About_Page_Text is not None and About_Page_Text != "":
                        helpMenu.add_command(label="About...", command=self.showAboutPopup)
                helpMenu.add_command(label="Simple Randomizer Maker", command=self.showSRMPopup)
                menubar.add_cascade(label="Help", menu=helpMenu)
                self.top.config(menu=menubar)

                self.style.map('TCheckbutton',background=
                        [('selected', _bgcolor), ('active', _ana2color)])
                self.style.map('TRadiobutton',background=
                        [('selected', _bgcolor), ('active', _ana2color)])

                vMult = 700.0/600

                # Rom Input Label
                self.Label_RomInput = ttk.Label(self.top)
                self.Label_RomInput.configure(background="#d9d9d9")
                self.Label_RomInput.configure(foreground="#000000")
                self.Label_RomInput.configure(font="TkDefaultFont")
                self.Label_RomInput.configure(relief="flat")
                self.Label_RomInput.configure(anchor='w')
                self.Label_RomInput.configure(justify='left')

                # Rom Input Entry
                self.Entry_RomInput = ttk.Entry(self.top)
                self.Entry_RomInput.configure(state='readonly')
                self.Entry_RomInput.configure(background="#000000")
                self.Entry_RomInput.configure(cursor="ibeam")

                # Change Rom Source Buttons
                if len(Rom_Name) > 1:
                        btnSize = .035
                        changeRomVal = btnSize*2 + .01
                        # Previous Source Rom Button
                        self.Button_PrevSourceRom = ttk.Button(self.top)
                        self.Button_PrevSourceRom.place(relx=.035, rely=.0365*vMult, relheight=.057*vMult, relwidth=btnSize)
                        self.Button_PrevSourceRom.configure(command=self.decrementAndSetRomInput)
                        self.Button_PrevSourceRom.configure(takefocus="")
                        self.Button_PrevSourceRom.configure(text='<')

                        # Next Source Rom Button
                        self.Button_NextSourceRom = ttk.Button(self.top)
                        self.Button_NextSourceRom.place(relx=.035+btnSize+.005, rely=.0365*vMult, relheight=.057*vMult, relwidth=btnSize)
                        self.Button_NextSourceRom.configure(command=self.incrementAndSetRomInput)
                        self.Button_NextSourceRom.configure(takefocus="")
                        self.Button_NextSourceRom.configure(text='>')
                else:
                        changeRomVal = 0

                # Rom Input Label and Entry
                self.setRomInput()

                # Rom Input Button
                self.Button_RomInput = ttk.Button(self.top)
                self.Button_RomInput.place(relx=.845, rely=.0365*vMult, relheight=.057*vMult, relwidth=.12)
                self.Button_RomInput.configure(command=self.setSourceRom)
                self.Button_RomInput.configure(takefocus="")
                self.Button_RomInput.configure(text='Load File')

                # Use Settings Radio Button
                self.RadioButton_UseSettings = ttk.Radiobutton(self.top)
                self.RadioButton_UseSettings.place(relx=.035, rely=.11*vMult, relheight=.05*vMult, relwidth=self.getTextLength('Use Settings'))
                self.RadioButton_UseSettings.configure(variable=useSeed)
                self.RadioButton_UseSettings.configure(value="0")
                self.RadioButton_UseSettings.configure(text='Use Settings')
                self.RadioButton_UseSettings.configure(compound='none')
                self.RadioButton_UseSettings_tooltip = ToolTip(self.RadioButton_UseSettings, self.tooltip_font, 'Use the settings defined below to create a random seed.')

                # Use Seed Radio Button
                self.RadioButton_UseSeed = ttk.Radiobutton(self.top)
                self.RadioButton_UseSeed.place(relx=.035-.01+.81-self.getTextLength("W"*(stringLen+1))-self.getTextLength('Use Seed'), rely=.11*vMult, relheight=.057*vMult, relwidth=self.getTextLength('Use Seed'))
                self.RadioButton_UseSeed.configure(variable=useSeed)
                self.RadioButton_UseSeed.configure(text='''Use Seed''')
                self.RadioButton_UseSeed_tooltip = ToolTip(self.RadioButton_UseSeed, self.tooltip_font, 'Recreate a specific set of changes according to a seed.')

                # Seed Input Entry
                self.Entry_SeedInput = ttk.Entry(self.top)
                # old relx=.37+self.getTextLength('Use Seed')
                self.Entry_SeedInput.place(relx=.035-.01+.81-self.getTextLength("W"*(stringLen+1)), rely=.11*vMult, relheight=.05*vMult, relwidth=self.getTextLength("W"*(stringLen+1)))
                self.Entry_SeedInput.configure(state='normal')
                self.Entry_SeedInput.configure(textvariable=seedInput)
                self.Entry_SeedInput.configure(takefocus="")
                self.Entry_SeedInput.configure(cursor="ibeam")
                self.Entry_SeedInput.bind('<Key>',self.keepUpperCharsSeed)
                self.Entry_SeedInput.bind('<KeyRelease>',self.keepUpperCharsSeed)

                # Frame
                self.TFrame1 = ttk.Frame(self.top)
                self.TFrame1.place(relx=.035, rely=.18*vMult, relheight=.55*vMult, relwidth=.93)
                self.TFrame1.configure(relief='groove')
                self.TFrame1.configure(borderwidth="2")
                self.TFrame1.configure(relief="groove")

                # Change Ruleset Page Buttons
                if len(Optional_Rulesets) > 14:
                        btnSize = .035
                        # Previous Source Rom Button
                        self.Button_PrevRulesetPage = ttk.Button(self.top)
                        self.Button_PrevRulesetPage.place(relx=.93-btnSize-.005, rely=(.18+.55-.057)*vMult, relheight=.057*vMult, relwidth=btnSize)
                        self.Button_PrevRulesetPage.configure(command=self.decrementAndSetDisplayedRulesets)
                        self.Button_PrevRulesetPage.configure(takefocus="")
                        self.Button_PrevRulesetPage.configure(text='<')

                        # Next Source Rom Button
                        self.Button_NextRulesetPage = ttk.Button(self.top)
                        self.Button_NextRulesetPage.place(relx=.93, rely=(.18+.55-.057)*vMult, relheight=.057*vMult, relwidth=btnSize)
                        self.Button_NextRulesetPage.configure(command=self.incrementAndSetDisplayedRulesets)
                        self.Button_NextRulesetPage.configure(takefocus="")
                        self.Button_NextRulesetPage.configure(text='>')

                # Ruleset Check Buttons, Number of Seeds Label, Number of Seeds Dropdown
                self.CheckButtons = []
                self.CheckButtons_tooltips = []
                global optRulesetValues
                for i in range(len(Optional_Rulesets)):
                        self.CheckButtons.append(ttk.Checkbutton(self.top)) # self.TFrame1 to put in frame
                        self.CheckButtons[i].configure(variable=optRulesetValues[i])
                        self.CheckButtons[i].configure(offvalue="0")
                        self.CheckButtons[i].configure(onvalue="1")
                        self.CheckButtons[i].configure(takefocus="")
                        self.CheckButtons[i].configure(text=Optional_Rulesets[i].name)
                        self.CheckButtons_tooltips.append(ToolTip(self.CheckButtons[i], self.tooltip_font, Optional_Rulesets[i].description))
                self.Label_NumSeeds = ttk.Label(self.top)
                self.Label_NumSeeds.configure(background="#d9d9d9")
                self.Label_NumSeeds.configure(foreground="#000000")
                self.Label_NumSeeds.configure(font="TkDefaultFont")
                self.Label_NumSeeds.configure(relief="flat")
                self.Label_NumSeeds.configure(anchor='w')
                self.Label_NumSeeds.configure(justify='left')
                self.Label_NumSeeds.configure(text='# of Seeds')
                self.Label_NumSeeds_tooltip = ToolTip(self.Label_NumSeeds, self.tooltip_font, 'How many seeds would you like to generate?')
                self.ComboBox_NumSeeds = ttk.Combobox(self.top)
                self.ComboBox_NumSeeds.configure(values=['1','2','3','4','5','6','7','8','9','10','11','12','13','14','15','16','17','18','19','20'])
                self.ComboBox_NumSeeds.configure(state='readonly')
                self.ComboBox_NumSeeds.configure(textvariable=numSeeds)
                self.setDisplayedRulesets()

                # Text Log Check Button
                self.CheckButton_GenerateTextLog = ttk.Checkbutton(self.top)
                self.CheckButton_GenerateTextLog.place(relx=.25, rely=.895, relheight=.05*vMult, relwidth=.20)
                self.CheckButton_GenerateTextLog.configure(variable=generateLog)
                self.CheckButton_GenerateTextLog.configure(takefocus="")
                self.CheckButton_GenerateTextLog.configure(text='Generate Text Log')
                self.CheckButton_GenerateTextLog_tooltip = ToolTip(self.CheckButton_GenerateTextLog, self.tooltip_font, 'Would you like to generate a text file that details what abilities are tied to each enemy/object in the created seed?')

                # Create Rom Button
                self.Button_CreateRom = ttk.Button(self.top)
                self.Button_CreateRom.place(relx=.55, rely=.8915, relheight=.057*vMult, relwidth=.144)
                self.Button_CreateRom.configure(takefocus="")
                self.Label_NumSeeds.configure(anchor='w')
                self.Button_CreateRom.configure(text='''Randomize!''')

                # Other
                self.RadioButton_UseSettings.configure(command=self.prepareSettingsAndSeed)
                self.RadioButton_UseSeed.configure(command=self.prepareSettingsAndSeed)
                self.Button_CreateRom.configure(command=self.attemptRandomize)
                for i in range(len(Optional_Rulesets)):
                        self.CheckButtons[i].configure(command=self.prepareSettingsFromDependencies)
                self.prepareSettingsFromDependencies()

        def getTextLength(self, text):
                return .03+self.font.measure(text)/1000.0

        def getMaxColumnWidth(self, num):
                lower = 5 * (num//5)
                upper = lower + 5
                sizeArr = []
                for i in range(lower, min(upper, len(Optional_Rulesets))):
                        # sizeArr.append(self.getTextLength(Optional_Rulesets[i].name)-.03)
                        for j in range(Optional_Rulesets[i].name.count('\n') + 1):
                                sizeArr.append(self.getTextLength(Optional_Rulesets[i].name.split('\n')[j])-.03)
                if len(sizeArr) == 0:
                        return self.getTextLength("# of Seeds")-.03
                return max(sizeArr)

        def prepareSettingsAndSeed(self, unused=None):
                if useSeed.get()=="1":
                        self.Label_NumSeeds.configure(state="disabled")
                        self.ComboBox_NumSeeds.configure(state="disabled")
                        for button in self.CheckButtons:
                                button.configure(state="disabled")
                else:
                        self.Label_NumSeeds.configure(state="normal")
                        self.ComboBox_NumSeeds.configure(state="readonly")
                        for button in self.CheckButtons:
                                button.configure(state="normal")
                        self.prepareSettingsFromDependencies()

        def prepareSettingsFromDependencies(self):
                for i in range(len(self.CheckButtons)):
                        currCheckButton = self.CheckButtons[i]
                        firstIndex = currRulesetPage*15
                        lastIndex = min((currRulesetPage+1)*15, len(Optional_Rulesets)) # last index exclusive
                        if not (firstIndex <= i < lastIndex):
                                currCheckButton.configure(state="disabled")
                                continue
                        currCheckButton.configure(state="normal")
                        for j in range(len(self.CheckButtons)):
                                currRulesetVal = optRulesetValues[j].get()
                                currRulesetName = Optional_Rulesets[j].originalName
                                if ((currRulesetVal == "1") and (currRulesetName in Optional_Rulesets[i].must_be_disabled)
                                        ) or ((currRulesetVal == "0") and (currRulesetName in Optional_Rulesets[i].must_be_enabled)):
                                        optRulesetValues[i].set("0")
                                        currCheckButton.configure(state="disabled")
                                        break

        def decrementAndSetDisplayedRulesets(self):
                global currRulesetPage
                currRulesetPage -= 1
                if currRulesetPage < 0:
                        currRulesetPage = len(Optional_Rulesets) // 15
                self.setDisplayedRulesets()

        def incrementAndSetDisplayedRulesets(self):
                global currRulesetPage
                currRulesetPage += 1
                if currRulesetPage > len(Optional_Rulesets) // 15:
                        currRulesetPage = 0
                self.setDisplayedRulesets()

        def setDisplayedRulesets(self):
                # Ruleset Check Buttons
                firstIndex = currRulesetPage*15
                lastIndex = min((currRulesetPage+1)*15, len(Optional_Rulesets)) # last index exclusive
                rulesetsOnCurrPage = Optional_Rulesets[currRulesetPage*15:min((currRulesetPage+1)*15, len(Optional_Rulesets))]
                numOptRulesets = lastIndex - firstIndex
                xShiftArray = spaceOut(min(numOptRulesets//5 + 1, 3), .3, numDecimalPlaces=3)
                yShiftArray = spaceOut(min(numOptRulesets+1, 5), .09, numDecimalPlaces=3)
                optRulesetNum = 0
                for i in range(len(Optional_Rulesets)):
                        tempMaxLen = 0
                        tempNumLines = 0
                        for line in Optional_Rulesets[i].name.split('\n'):
                                tempMaxLen = max(tempMaxLen, self.getTextLength(line))
                                tempNumLines += 1
                        if firstIndex <= i < lastIndex:
                                self.CheckButtons[i].place(relx=.475-self.getMaxColumnWidth(optRulesetNum)/2+xShiftArray[optRulesetNum//5], rely=(.40+yShiftArray[optRulesetNum%5])*vMult, relheight=max(self.fontHeight*tempNumLines*vMult, 0.05), relwidth=tempMaxLen+.03)
                                optRulesetNum += 1
                        else:
                                self.CheckButtons[i].place(relx=10, rely=10, relheight=max(self.fontHeight*tempNumLines*vMult, 0.05), relwidth=tempMaxLen+.03)

                if optRulesetNum < 15:
                        # Number of Seeds Label
                        seedX = .475-self.getMaxColumnWidth(optRulesetNum)/2+xShiftArray[optRulesetNum//5]
                        self.Label_NumSeeds.place(relx=seedX, rely=(.40+yShiftArray[optRulesetNum%5])*vMult, relheight=.05*vMult, relwidth=.11)
                        # Number of Seeds Dropdown
                        self.ComboBox_NumSeeds.place(relx=seedX, rely=(.45+yShiftArray[optRulesetNum%5])*vMult, relheight=.05*vMult, relwidth=.088)
                else:
                        self.Label_NumSeeds.place(relx=10, rely=10, relheight=.05*vMult, relwidth=.11)
                        self.ComboBox_NumSeeds.place(relx=10, rely=10, relheight=.05*vMult, relwidth=.088)
                self.prepareSettingsAndSeed()

        def decrementAndSetRomInput(self):
                global currRomIndex
                currRomIndex -= 1
                if currRomIndex < 0:
                        currRomIndex = len(Rom_Name) - 1
                self.setRomInput()

        def incrementAndSetRomInput(self):
                global currRomIndex
                currRomIndex += 1
                if currRomIndex >= len(Rom_Name):
                        currRomIndex = 0
                self.setRomInput()

        def setRomInput(self):
                romTextLength = self.getTextLength(Rom_Name[currRomIndex])
                self.Label_RomInput.place(relx=.035+changeRomVal, rely=.04*vMult, relheight=.05*vMult, relwidth=romTextLength)
                self.Label_RomInput.configure(text=Rom_Name[currRomIndex])
                self.Entry_RomInput.place(relx=.035+changeRomVal+romTextLength-.01, rely=.04*vMult, relheight=.05*vMult, relwidth=.81-romTextLength-changeRomVal)
                self.Entry_RomInput.configure(textvariable=sourceRoms[currRomIndex])

        def setSourceRom(self):
                global sourceRoms
                currRFF = Rom_File_Format[currRomIndex % len(Rom_File_Format)]
                if currRFF is None or currRFF == "":
                        sourceRoms[currRomIndex].set(askopenfilename())
                else:
                        sourceRoms[currRomIndex].set(askopenfilename(filetypes=[("Files", "*."+currRFF)]))
                if sourceRoms[currRomIndex].get() != "":
                        with open(sourceRoms[currRomIndex].get(), "rb") as inputFile:
                                fileBytes = inputFile.read()
                        currHash = Rom_Hash[currRomIndex % len(Rom_Hash)]
                        if (currHash is not None) and (currHash != ""):
                                fileHash = str(hex(binascii.crc32(fileBytes)))[2:].zfill(8).upper()
                                if currHash.upper() != fileHash:
                                        showerror("Incorrect File", "Incorrect file; CRC32 does not match expected hash.\n\nExpected: "+currHash.upper()+"\nGot: "+fileHash)
                                        sourceRoms[currRomIndex].set("")

        def keepUpperCharsSeed(self, unused):
                global seedInput
                seedInput.set(''.join(ch.upper() for ch in seedInput.get() if ch.isalpha() or ch.isdigit()))
                seedInput.set(seedInput.get()[:stringLen])
                useSeed.set("1")
                self.prepareSettingsAndSeed()

        def attemptRandomize(self):
                global optionalRulesetsList
                global optRulesetValues

                optionalRulesetsList = [("", 0)] * len(optRulesetValues)
                for i in range(len(optRulesetValues)):
                        optionalRulesetsList[i] = (Optional_Rulesets[i].name, int(optRulesetValues[i].get()))
                results = randomize()
                print("\n")
                if results[0]:
                        showinfo("Success!", results[1])
                else:
                        showerror("Error", results[1])

        def showHelpPopup(self):
                showinfo("Help",
                        "To learn more about an option, move your mouse over it."
                        +"\n"+limitedString("You can generate multiple unique ROMs at once by changing the # of seeds.", 55, "- ")
                        +"\n"+limitedString("You can also generate a text log that gives information about a created seed.", 55, "- ")
                        +"\n"+limitedString("Generated ROMs will be placed in an \"output\" folder, which will be in the same folder as this program.", 55, "- "))

        def showAboutPopup(self):
                showinfo("About", About_Page_Text)

        def showSRMPopup(self):
                showinfo("Simple Randomizer Maker v1.262", "This was made using\nMips96's Simple Randomizer Maker.\n\nhttps://github.com/Mips96/SimpleRandomizerMaker")

# ======================================================
# Support code for Balloon Help (also called tooltips).
# Found the original code at:
# http://code.activestate.com/recipes/576688-tooltip-for-tkinter/
# Modified by Rozen to remove Tkinter import statements and to receive
# the font as an argument.
# ======================================================

from time import localtime, strftime

class ToolTip(tk.Toplevel):
        """
        Provides a ToolTip widget for Tkinter.
        To apply a ToolTip to any Tkinter widget, simply pass the widget to the
        ToolTip constructor
        """
        def __init__(self, wdgt, tooltip_font, msg=None, msgFunc=None,
                                 delay=0.5, follow=True):
                """
                Initialize the ToolTip

                Arguments:
                  wdgt: The widget this ToolTip is assigned to
                  tooltip_font: Font to be used
                  msg:  A static string message assigned to the ToolTip
                  msgFunc: A function that retrieves a string to use as the ToolTip text
                  delay:   The delay in seconds before the ToolTip appears(may be float)
                  follow:  If True, the ToolTip follows motion, otherwise hides
                """
                self.wdgt = wdgt
                # The parent of the ToolTip is the parent of the ToolTips widget
                self.parent = self.wdgt.master
                # Initalise the Toplevel
                tk.Toplevel.__init__(self, self.parent, bg='black', padx=1, pady=1)
                # Hide initially
                self.withdraw()
                # The ToolTip Toplevel should have no frame or title bar
                self.overrideredirect(True)

                # The msgVar will contain the text displayed by the ToolTip
                self.msgVar = tk.StringVar()
                if msg is None:
                        self.msgVar.set('No message provided')
                else:
                        self.msgVar.set(msg)
                self.msgFunc = msgFunc
                self.delay = delay
                self.follow = follow
                self.visible = 0
                self.lastMotion = 0
                # The text of the ToolTip is displayed in a Message widget
                tk.Message(self, textvariable=self.msgVar, bg='#FFFFDD',
                                font=tooltip_font,
                                aspect=1000).grid()

                # Add bindings to the widget.  This will NOT override
                # bindings that the widget already has
                self.wdgt.bind('<Enter>', self.spawn, '+')
                self.wdgt.bind('<Leave>', self.hide, '+')
                self.wdgt.bind('<Motion>', self.move, '+')

        def spawn(self, event=None):
                """
                Spawn the ToolTip.  This simply makes the ToolTip eligible for display.
                Usually this is caused by entering the widget

                Arguments:
                  event: The event that called this funciton
                """
                self.visible = 1
                # The after function takes a time argument in milliseconds
                self.after(int(self.delay * 1000), self.show)

        def show(self):
                """
                Displays the ToolTip if the time delay has been long enough
                """
                if self.visible == 1 and time() - self.lastMotion > self.delay:
                        self.visible = 2
                if self.visible == 2:
                        self.deiconify()

        def move(self, event):
                """
                Processes motion within the widget.
                Arguments:
                  event: The event that called this function
                """
                self.lastMotion = time()
                # If the follow flag is not set, motion within the
                # widget will make the ToolTip disappear
                #
                if self.follow is False:
                        self.withdraw()
                        self.visible = 1

                # Offset the ToolTip 10x10 pixes southwest of the pointer
                self.geometry('+%i+%i' % (event.x_root+20, event.y_root-10))
                try:
                        # Try to call the message function.  Will not change
                        # the message if the message function is None or
                        # the message function fails
                        self.msgVar.set(self.msgFunc())
                except:
                        pass
                self.after(int(self.delay * 1000), self.show)

        def hide(self, event=None):
                """
                Hides the ToolTip.  Usually this is caused by leaving the widget
                Arguments:
                  event: The event that called this function
                """
                self.visible = 0
                self.withdraw()

        def update(self, msg):
                """
                Updates the Tooltip with a new message. Added by Rozen
                """
                self.msgVar.set(msg)

# ===========================================================
#                                  End of Class ToolTip
# ===========================================================

def set_Tk_var():
        global sourceRoms
        sourceRoms = []
        for i in range(len(Rom_Name)):
                sourceRoms.append(tk.StringVar())
        global optRulesetValues
        optRulesetValues = []
        for i in range(len(Optional_Rulesets)):
                optRulesetValues.append(tk.StringVar())
        global numSeeds
        numSeeds = tk.StringVar()
        global useSeed
        useSeed = tk.StringVar()
        global seedInput
        seedInput = tk.StringVar()
        global generateLog
        generateLog = tk.StringVar()
        global message
        message = tk.StringVar()
        message.set('')
        initVars()

def initVars():
        useSeed.set("0")
        numSeeds.set("1")
        generateLog.set("1")
        for val in optRulesetValues:
                val.set("0")
        message.set("Move your mouse over a label to learn more about it.")

def init(top, gui, *args, **kwargs):
        global w, top_level, root
        w = gui
        top_level = top
        root = top

def destroy_window(endProg=False):
        # Function which closes the window.
        global top_level
        top_level.destroy()
        top_level = None
        if endProg:
                sys.exit()

if __name__ == '__main__':
        main()
