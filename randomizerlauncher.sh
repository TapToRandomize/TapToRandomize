#!/bin/bash


#Handle ini file
INI_PATH=/media/fat/Scripts/randomizerlauncher.ini
if [ ! -f "$INI_PATH" ]
then
    # Prefer the compiled Go builder: single-pass ROM discovery + ini emit,
    # ~9x faster than the bash setup on a cold CIFS ROM tree (byte-parity
    # verified). Fall back to randomizerlaunchersetup.sh when the binary is
    # absent or fails.
    ROMSCAN=/media/fat/Scripts/romscan
    if [ -x "$ROMSCAN" ]; then
        "$ROMSCAN" -dir /media/fat/Scripts || randomizerlaunchersetup.sh
    else
        randomizerlaunchersetup.sh
    fi
fi
if [ -f "$INI_PATH" ]
then
        source <(grep "=" "$INI_PATH"|tr -d '\r')
fi

# Resolve a Python interpreter once. Prefer the bundled armhf CPython 3.12
# (shipped to run Archipelago from source; Archipelago 0.6.x needs 3.10+ while
# stock MiSTer only has 3.9). Fall back to the stock interpreter when it is
# absent. Stock MiSTer guarantees python3 (3.9.x), not a bare "python". Fail
# fast if neither is present.
BUNDLED_PY="${RandomizerBasedir:-/media/fat/Scripts/randomizers}/python-armhf/bin/python3.12"
if [ -x "$BUNDLED_PY" ]; then
    PY="$BUNDLED_PY"
else
    PY="$(command -v python3 || command -v python || true)"
fi
if [ -z "$PY" ]; then
    echo "ERROR: No Python interpreter found (need python3 or python)." >&2
    exit 1
fi

# Anchor to the install directory so relative "cd randomizers/..." paths work
# regardless of where the launcher was invoked from.
cd /media/fat/Scripts 2>/dev/null || cd "$(dirname "$0")" 2>/dev/null || true

shift_old_seeds(){
        mkdir -p "$BaseRandoDir/current"
        mkdir -p "$BaseRandoDir/archive"
        SeedInCurrent=$(ls -1 "$BaseRandoDir/current" | wc -l)
        if (( SeedInCurrent > 0 )); then
                for filename in $BaseRandoDir/current/*; do
                        mv "$filename" "$BaseRandoDir/archive"
                done
                cd "$BaseRandoDir/archive"
                ls -1tr | head -n -$KeepSeeds | while IFS= read -r f; do rm -f -- "$f"; done
                cd /media/fat/Scripts
        fi
}
archipelago_generate(){
        EnvIdentifier='ap'
	setupPythonEnv
	# Pre-install the headless Archipelago dependency set into the venv: the
	# project's requirements.txt minus kivy/cython/cymem (GUI/build-only, no
	# armhf wheels on stock MiSTer), plus three the stock list omits or adds in
	# 0.6.x:
	#   - requests: the sm (Super Metroid) world imports it at load time.
	#   - setuptools<81: the pokee (Pokemon Emerald) world imports pkg_resources,
	#     which setuptools 81+ no longer ships.
	#   - pathspec: a 0.6.x runtime dependency (world/option machinery).
	# ModuleUpdate is patched at build time to skip auto-install
	# (scripts/bundle-archipelago.sh), so this pre-install is the sole
	# dependency mechanism.
	# Compiled deps with no prebuilt armhf wheel (PyYAML, bsdiff4, and pyevermizer
	# for soe) ship as prebuilt armhf wheels under wheels-armhf/, built natively on
	# the armhf host (scripts/build-wheels.sh) or cross-compiled with Docker
	# (scripts/build-wheels-docker.sh). They install from the local wheels only
	# (--no-index), so no compiler is needed on the MiSTer and a future PyPI
	# release cannot pull an uncompilable sdist. The remaining deps ship cp312
	# armhf wheels or are pure-python and come from PyPI. zilliandomizer (zillion) is
	# GitHub-only, so it is vendored (vendor/zilliandomizer) and built from source
	# by scripts/build-vendored-wheels.sh.
	if [ -d "$RandomizerBasedir/wheels-armhf" ]; then
		python -m pip install --no-index --find-links "$RandomizerBasedir/wheels-armhf" PyYAML bsdiff4 pyevermizer zilliandomizer --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
		python -m pip install colorama websockets jellyfish jinja2 schema platformdirs certifi orjson typing_extensions pathspec requests "setuptools<81" --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
	else
		python -m pip install colorama websockets PyYAML jellyfish jinja2 schema bsdiff4 platformdirs certifi orjson typing_extensions pathspec requests "setuptools<81" --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
	fi
	python $RandomizerBasedir/yamlupdater.py
        if [[ -z ${TmpDir} ]]; then
                echo "TmpDir variable does not exist; if TmpDir is not set, this cannot run."
                return 1
        else
                mkdir -p "$TmpDir"
                rm -f "$TmpDir"/*
                cp "$BaseYamlDir/host.yaml" "$ArchipelagoDir/"
                # Run Generate/Patch from source with the venv interpreter (built
                # from the bundled Python). The zip output path comes from
                # host.yaml (yamlupdater sets it to TmpDir).
                python "$ArchipelagoDir/Generate.py" --player_files_path "$ArchipelagoPlayerDir"
                unzip "$TmpDir"/*.zip -d "$TmpDir/"
                python "$ArchipelagoDir/Patch.py" "$TmpDir"/AP_*P1*.ap*
                cp "$TmpDir"/AP*$ArchipelagoFileEnding "$BaseRandoDir/current"
                rm -f "$TmpDir"/*
        fi
}
actraiser_optionstring(){
        aroptions=''
        if (( ARExtraLives > 0 )); then
                aroptions="-E $aroptions"
        fi
        if (( ARUnlimitedLives > 0 )); then
                aroptions="-U $aroptions"
        fi
        if (( ARDeathCount > 0 )); then
                aroptions="-D $aroptions"
        fi
        if (( ARSwordUpgrade > 0 )); then
                aroptions="-Z $aroptions"
        fi
        case $ARMarhana in
                L) aroptions="-L $aroptions" ;;
                R) aroptions="-R $aroptions" ;;
        esac
        case $ARBossRush in
                C) aroptions="-C $aroptions" ;;
                S) aroptions="-S $aroptions" ;;
        esac
        seed=$RANDOM
        aroptions="$aroptions -s $seed -o $BaseRandoDir/current/$seed.sfc ar.sfc"
        echo "$aroptions"
}
bof3vv_options(){
        bof3vvoptions='-'
        if (( BOF3Abilities > 0 )); then
                bof3vvoptions="{$bof3vvoptions}a"
        fi
        if (( BOF3Characters > 0 )); then
                bof3vvoptions="{$bof3vvoptions}c"
        fi
        if (( BOF3Enemies > 0 )); then
                bof3vvoptions="{$bof3vvoptions}e"
        fi
        if (( BOF3DragonLoc > 0 )); then
                bof3vvoptions="{$bof3vvoptions}g"
        fi
        if (( BOF3Masters > 0 )); then
                bof3vvoptions="{$bof3vvoptions}m"
        fi
        if (( BOF3Items > 0 )); then
                bof3vvoptions="{$bof3vvoptions}q"
        fi
        if (( BOF3Shops > 0 )); then
                bof3vvoptions="{$bof3vvoptions}s"
        fi
        if (( BOF3Treasure > 0 )); then
                bof3vvoptions="{$bof3vvoptions}t"
        fi        
        seed=$RANDOM
        echo "$bof3vvoptions"
}
bof2_options(){
        bof2flags=''
        if (( BOF2Fusions > 0 )); then
                bof2flags="${bof2flags}f"
        fi
        if (( BOF2Treasure > 0 )); then
                bof2flags="${bof2flags}t"
        fi
        if (( BOF2Monsters > 0 )); then
                bof2flags="${bof2flags}m"
        fi
        if (( BOF2MonsterNames > 0 )); then
                bof2flags="${bof2flags}n"
        fi
        if (( BOF2Shops > 0 )); then
                bof2flags="${bof2flags}p"
        fi
        if (( BOF2Items > 0 )); then
                bof2flags="${bof2flags}q"
        fi
        if (( BOF2Stats > 0 )); then
                bof2flags="${bof2flags}c"
        fi
        if (( BOF2Spells > 0 )); then
                bof2flags="${bof2flags}s"
        fi
        if (( BOF2Cooking > 0 )); then
                bof2flags="${bof2flags}w"
        fi
        echo "$bof2flags"
}
wb3_options(){
        wb3flags=()
        if (( WB3Entrance > 0 )); then
                wb3flags+=(--entrance on)
        else
                wb3flags+=(--entrance off)
        fi
        if (( WB3InitEquip > 0 )); then
                wb3flags+=(--initequip on)
        else
                wb3flags+=(--initequip off)
        fi
        if (( WB3InitHearts > 0 )); then
                wb3flags+=(--inithearts on)
        else
                wb3flags+=(--inithearts off)
        fi
        if (( WB3MinHeart > 0 )); then
                wb3flags+=(--minheart require)
        else
                wb3flags+=(--minheart none)
        fi
        if (( WB3Biomeka > 0 )); then
                wb3flags+=(--biomeka easy)
        else
                wb3flags+=(--biomeka standard)
        fi
        echo "${wb3flags[*]}"
}
dw_options(){
        # Assemble the Digimon World randomizer settings JSON from toggles.
        local dig=false tech=false starter=false chest=false evo=false patch=false
        (( DW1Digimon   > 0 )) && dig=true
        (( DW1Techs     > 0 )) && tech=true
        (( DW1Starters  > 0 )) && starter=true
        (( DW1Chests    > 0 )) && chest=true
        (( DW1Evolution > 0 )) && evo=true
        (( DW1Patches   > 0 )) && patch=true
        local seed="$RANDOM"
        dwsettings=$(cat <<JSON
{
  "general": { "LogLevel": "casual", "InputFile": "dw.bin", "OutputFile": "dw.bin", "Seed": "$seed", "Hash": "" },
  "digimon": { "Enabled": $dig, "MatchValue": true, "ValuableItemCutoff": 1000, "DroppedItem": true, "DropRate": true },
  "techs": { "Enabled": $tech, "Power": true, "RandomizationMode": "random", "Cost": true, "Accuracy": true, "Effect": true, "EffectChance": true, "TypeEffectiveness": true },
  "starter": { "Enabled": $starter, "Fresh": true, "InTraining": true, "Rookie": true, "Champion": true, "Ultimate": true, "UseWeakestTech": true, "Digimon": "Random" },
  "recruitment": { "Enabled": true },
  "chests": { "Enabled": $chest, "AllowEvolutionItems": true },
  "tokomon": { "Enabled": true, "ConsumableOnly": false },
  "techGifts": { "Enabled": true },
  "mapItems": { "Enabled": true, "MatchValue": true, "ValuableItemCutoff": 1000, "FoodOnly": false },
  "evolution": { "Enabled": $evo, "Requirements": true, "ObtainAllMode": false, "SpecialEvolutions": true },
  "patches": { "Enabled": $patch }
}
JSON
)
}
ffl2_options(){
	    ffl2options='-'
        if (( FFL2Evolutions > 0 )); then
                ffl2options="{$ffl2options}e"
        fi
        if (( FFL2Formations > 0 )); then
                ffl2options="{$ffl2options}f"
        fi
        if (( FFL2Items > 0 )); then
                ffl2options="{$ffl2options}i"
        fi
        if (( FFL2MonsterSkills > 0 )); then
                ffl2options="{$ffl2options}k"
        fi
        if (( FL2MonsterStats > 0 )); then
                ffl2options="{$ffl2options}m"
        fi
        if (( FFL2MutantSkills > 0 )); then
                ffl2options="{$ffl2options}u"
        fi
        if (( FFL2Shops > 0 )); then
                ffl2options="{$ffl2options}s"
        fi
        if (( FFL2Treasure > 0 )); then
                ffl2options="{$ffl2options}t"
        fi        
        seed=$RANDOM
        echo "$ffl2options"
}
fft_options(){
		fftoptions='-'
        if (( FFTAbilities > 0 )); then
                fftoptions="{$fftoptions}a"
        fi
        if (( FFTMusic > 0 )); then
                fftoptions="{$fftoptions}c"
        fi
        if (( FFTFormations > 0 )); then
                fftoptions="{$fftoptions}f"
        fi
        if (( FFTJobInnates > 0 )); then
                fftoptions="{$fftoptions}i"
        fi
        if (( FFTJobStats > 0 )); then
                fftoptions="{$fftoptions}j"
        fi
        if (( FFTShop > 0 )); then
                fftoptions="{$fftoptions}p"
        fi
        if (( FFTMaps > 0 )); then
                fftoptions="{$fftoptions}m"
        fi
        if (( FFTTrophies > 0 )); then
                fftoptions="{$fftoptions}t"
        fi
        if (( FFTUnits > 0 )); then
                fftoptions="{$fftoptions}u"
        fi
        if (( FFTWeapons > 0 )); then
                fftoptions="{$fftoptions}w"
        fi
        if (( FFTStatus > 0 )); then
                fftoptions="{$fftoptions}y"
        fi        
        seed=$RANDOM
        echo "$fftoptions"
}
tw_options(){
        twoptions='-'
        if (( TWCharacters > 0 )); then
                twoptions="{$twoptions}c"
        fi
        if (( TWItems > 0 )); then
                twoptions="{$twoptions}i"
        fi
        if (( TWSpells > 0 )); then
                twoptions="{$twoptions}l"
        fi
        if (( TWMonsters > 0 )); then
                twoptions="{$twoptions}m"
        fi
        if (( TWMonsterMovements > 0 )); then
                twoptions="{$twoptions}o"
        fi
        if (( TWCapsuleMonsters > 0 )); then
                twoptions="{$twoptions}p"
        fi
        if (( TWShops > 0 )); then
                twoptions="{$twoptions}s"
        fi
        if (( TWTreasure > 0 )); then
                twoptions="{$twoptions}t"
        fi
        if (( TWVanilla > 0 )); then
                twoptions="{$twoptions}v"
        fi
        if (( TWOpenWorld > 0 )); then
                twoptions="{$twoptions}w"
        fi
        seed=$RANDOM
        echo "$twoptions"
}
ffl3_options(){
        ffl3options='-'
        if (( FFL3Enemies > 0 )); then
                ffl3options="{$ffl3options}a"
        fi
        if (( FFL3Treasure > 0 )); then
                ffl3options="{$ffl3options}c"
        fi
        if (( FFL3Drops > 0 )); then
                ffl3options="{$ffl3options}d"
        fi
        if (( FFL3Stats > 0 )); then
                ffl3options="{$ffl3options}e"
        fi
        if (( FFL3Formations > 0 )); then
                ffl3options="{$ffl3options}f"
        fi
        if (( FFL3Equipment > 0 )); then
                ffl3options="{$ffl3options}q"
        fi
        if (( FFL3Shops > 0 )); then
                ffl3options="{$ffl3options}s"
        fi
        if (( FFL3Transformations > 0 )); then
                ffl3options="{$ffl3options}t"
        fi
        seed=$RANDOM
        echo "$ffl3options"
}
cotm_options(){
        echo -e "ignoreCleansing $COTMignoreCleansing #boolean\napplyAutoRunPatch $COTMapplyAutoRunPatch #boolean" > "options.txt"
        echo -e "applyNoDSSGlitchPatch $COTMapplyNoDSSGlitchPatch #boolean\napplyAllowSpeedDash $COTMapplyAllowSpeedDash #boolean" >> options.txt
        echo -e "breakIronMaidens $COTMbreakIronMaidens #boolean\nlastKeyRequired $COTMlastKeyRequired #int" >> options.txt
        echo -e "lastKeyAvailable $COTMlastKeyAvailable #int\napplyBuffFamiliars $COTMapplyBuffFamiliars #boolean" >> options.txt
        echo -e "applyBuffSubweapons $COTMapplyBuffSubweapons #boolean\napplyShooterStrength $COTMapplyShooterStrength #boolean" >> options.txt
        echo -e "doNotRandomizeItems $COTMdoNotRandomizeItems #boolean\nRandomItemHardMode $COTMRandomItemHardMode #boolean" >> options.txt
        echo -e "halveDSSCards $COTMhalveDSSCards #boolean\ncountdown $COTMcountdown #boolean\nsubweaponShuffle $COTMsubweaponShuffle #boolean" >> options.txt
        echo -e "noMPDrain $COTMnoMPDrain #boolean\nallBossesRequired $COTMallBossesRequired #boolean\ndssRunSpeed $COTMdssRunSpeed #boolean" >> options.txt
        echo -n -e "skipCutscenes $COTMskipCutscenes #boolean\nskipMagicItemTutorials $COTMskipMagicItemTutorials #boolean\nnerfRocWing $COTMnerfRocWing #boolean" >> options.txt
}
megaman_options(){
	mmoptions=""
	if (( MegaManWeapons == 0 )); then
		mmoptions="$mmoptions -w"
	fi
	if (( MegaManPalette == 0 )); then
		mmoptions="$mmoptions -p"
	fi
	if (( MegaManWeakness > 0 )); then
		mmoptions="$mmoptions +weakness"
	fi
	if (( MegaManBossDamage > 0 )); then
		mmoptions="$mmoptions +damagetoboss"
	fi
	if (( MegaManMusic > 0 )); then
		mmoptions="$mmoptions +music"
	fi
	if (( MegaManRoll > 0 )); then
		mmoptions="$mmoptions +roll"
	fi
	mmoptions="$mmoptions -i $MegaManRomPath -o $BaseRandoDir/current/MMRando.nes"
}
megaman(){
	    BaseRandoDir=$BaseGameDir/$BaseNesDir/$MegaManRandoDir
	    shift_old_seeds
	    cd randomizers/MegamanRandomizer/Randomizer/
	    megaman_options
	    "$PY" MMRando.py $mmoptions
	    cd ../../..
	    SystemForAutolaunch="NES"
}
build_options_flags_sj(){
        SJOptionsString=""
        if [ "$SolarJetmanRandomizeAstronaut" == "1" ]; then
                SJOptionsString="-a $SJOptionsString"
        fi
        if [ "$SolarJetmanRandomizePod" == "1" ]; then
                SJOptionsString="-r $SJOptionsString"
        fi
        if [ "$SolarJetmanRandomizeItems" == "1" ]; then
                SJOptionsString="-i $SJOptionsString"
        elif [ "$SolarJetmanRandomizeItemsWithLogic" == "1" ]; then
                SJOptionsString="-I $SJOptionsString"
        fi
        if [ "$SolarJetmanLateral" == "1" ]; then
                SJOptionsString="-l $SJOptionsString"
        fi
        if [ "$SolarJetmanRandomizePallette" == "1" ]; then
                SJOptionsString="-p $SJOptionsString"
        fi
        if [ "$SolarJetmanSeed" -gt 0 ]; then
                SJOptionsString="--seed $SolarJetmanSeed $SJOptionsString"
        fi
        if [ "$SolarJetmanMode" == "normal" ] || [ "$SolarJetmanMode" == "reckless" ] || [ "$SolarJetmanMode" == "goldhunt" ] ; then
                SJOptionsString="--mode $SolarJetmanMode $SJOptionsString"
        fi
        echo "$SJOptionsString"
}
setupPythonEnv(){
        "$PY" -m ensurepip
        if [ ! -e .venv$EnvIdentifier/bin/activate ]; then
            "$PY" -m venv .venv$EnvIdentifier
        fi
        . .venv$EnvIdentifier/bin/activate
}
ar(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$ARRandoDir
        shift_old_seeds
        EnvIdentifier="ar"
        cd randomizers/actraiser-randomizer/
        setupPythonEnv
        actraiser_optionstring
        cp "$ARRomPath" ./
        ARRomPathFinal="${ARRomPath##*/}"
        mv "$ARRomPathFinal" ar.sfc
        python actraiser_randomizer.py $aroptions
        rm ar.sfc
        cd ../../
        deactivate
        SystemForAutolaunch=SNES
}
bof3vv(){
        BaseRandoDir=$BaseGameDir/$BasePSXDir/$BOF3RandoDir
        shift_old_seeds
        EnvIdentifier="bof3"
        cd randomizers/bof3_vast_violence
        setupPythonEnv
        bof3vv_options
        cp "$BOF3RomPath" ./bof3.iso
        python randomizer.py bof3.iso "$bof3vvoptions" "$seed"
        rm bof3.iso
        mv bof3.*.iso $BaseRandoDir/current/
        cd ../../
        deactivate
        SystemForAutolaunch=PSX
}
ffl2(){
        BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$FFL2RandoDir
        shift_old_seeds
        EnvIdentifier="ffl2"
        cd randomizers/ffl2mp
        setupPythonEnv
        ffl2_options
        cp "$FFL2RomPath" ./ffl2.gb
        python randomizer.py ffl2.gb "$ffl2options" "$seed"
        rm ffl2.gb
        mv ffl2.*.gb $BaseRandoDir/current/
        cd ../../
        deactivate
        SystemForAutolaunch=GAMEBOY
}
fft(){
        BaseRandoDir=$BaseGameDir/$BasePSXDir/$FFTRandoDir
        shift_old_seeds
        EnvIdentifier="fft"
        cd randomizers/fftrctcr
        setupPythonEnv
        fft_options
        cp "$FFTRomPath" ./fft.iso
        python randomizer.py fft.iso "$fftoptions" "$seed"
        rm fft.iso
        mv fft.*.iso $BaseRandoDir/current/
        cd ../../
        deactivate
        SystemForAutolaunch=PSX
}
tw(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$TWRandoDir
        shift_old_seeds
        EnvIdentifier="tw"
        cd randomizers/terrorwave
        setupPythonEnv
        tw_options
        cp "$TWRomPath" ./lufia2.sfc
        python randomizer.py lufia2.sfc "$twoptions" "$seed"
        rm lufia2.sfc
        mv lufia2.*.sfc $BaseRandoDir/current/
        cd ../../
        deactivate
        SystemForAutolaunch=SNES
}
ffl3(){
        BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$FFL3RandoDir
        shift_old_seeds
        EnvIdentifier="ffl3"
        cd randomizers/ffl3rando
        setupPythonEnv
        ffl3_options
        cp "$FFL3RomPath" ./ffl3.gb
        python randomizer.py ffl3.gb "$ffl3options" "$seed"
        rm ffl3.gb
        mv ffl3.*.gb $BaseRandoDir/current/
        cd ../../
        deactivate
        SystemForAutolaunch=GAMEBOY
}
sacred(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$SacredRandoDir
        shift_old_seeds
        seed=$RANDOM
        EnvIdentifier="sacred"
        cd randomizers/Sacred-Randomizer/
        setupPythonEnv
        # PyYAML is the only hard dep; ship it as a prebuilt armhf wheel (no network).
        python -m pip install --no-index --find-links "$RandomizerBasedir/wheels-armhf" PyYAML --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
        python fe8_randomizer.py "$SacredRomPath" -c config.yaml -s "$seed" -o "$BaseRandoDir/current/$seed.gba"
        # Sacred also drops a companion .txt report next to the ROM; keep current/ ROM-only.
        rm "$BaseRandoDir/current/$seed.txt"
        cd ../../
        deactivate
        SystemForAutolaunch=GBA
}
alundra(){
        BaseRandoDir=$BaseGameDir/$BasePSXDir/$AlundraRandoDir
        shift_old_seeds
        seed=$RANDOM
        EnvIdentifier="alundra"
        cd randomizers/alundra/
        setupPythonEnv
        # The CHD->bin extractor needs zstandard (cdzs hunks); ship it as a wheel.
        python -m pip install --no-index --find-links "$RandomizerBasedir/wheels-armhf" zstandard --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
        # MiSTer PSX trees are chd-only: extract the data track to a raw .bin
        # (alundra requires exactly 600,359,760 bytes = the 1.1 US image).
        python chd_extract.py "$AlundraChdPath" input.bin
        # alundra has no --seed CLI arg; bake the seed into a preset copy so the
        # run is reproducible (the bundled binary honours the preset "seed" key).
        # default.json opens with a bare "{", so prepend the seed key after it
        # (printf/tail keeps this busybox-sed-safe on MiSTer).
        { printf '{\n    "seed": %s,\n' "$seed"; tail -n +2 presets/default.json; } > presets/taptorandomize.json
        ./alundra-randomizer --preset=taptorandomize --input=input.bin --outputRom="$BaseRandoDir/current/$seed.bin" --nopause
        rm input.bin
        # alundra also writes a spoiler-log .json next to the ROM; keep current/ ROM-only.
        rm "$BaseRandoDir/current/$seed.json"
        deactivate
        cd ../../
        SystemForAutolaunch=PSX
}
mg(){
	    BaseRandoDir=$BaseGameDir/$BaseMSXDir/$MGRandoDir
	    shift_old_seeds
	    EnvIdentifier="mg"
	    cd randomizers/mg-random/
	    cp $MGRomPath ./
	    "$PY" server2.py
	    cp random.rom $BaseRandoDir/current/$RANDOM.rom
	    rm *.rom
	    cd ../../
	    SystemForAutolaunch=MSX
	    
}
mn64(){
	    BaseRandoDir=$BaseGameDir/$BaseN64Dir/$MN64RandoDir
	    shift_old_seeds
	    cd randomizers/mn64rando/
	    export MN64_CONFIG=/media/fat/Scripts/randomizers/mn64rando/mn64_settings.yaml
	    cp "$MN64RomPath" ./mn64.z64
	    "$PY" randomizer.py mn64.z64 "" "$RANDOM"
	    rm mn64.z64
	    mv *.z64 $BaseRandoDir/current
	    cd ../../
	    SystemForAutolaunch=N64
}
landstalker(){
		BaseRandoDir=$BaseGameDir/$BaseGenesisDir/$LandstalkerRandoDir
	    shift_old_seeds
	    cd randomizers/randstalker/
	    ./randstalker --inputRom=$LandstalkerRomPath --outputRom=$BaseRandoDir/current --noPause --ingametracker --preset=presets/$LandstalkerPreset
	    cd ../../
	    SystemForAutolaunch=Genesis
}
sr(){
	    BaseRandoDir=$BaseGameDir/$BaseSnesDir/$ShadowrunRandoDir
	    shift_old_seeds
	    cd randomizers/shadowrun-randomizer
	    seed=$RANDOM
	    "$PY" shadowrun_randomizer.py -s $seed -o "$BaseRandoDir/current/$seed.sfc" "$ShadowrunRomPath"
	    cd ../../
	    SystemForAutolaunch=SNES
}
alttp-door(){
	    BaseRandoDir=$BaseGameDir/$BaseSnesDir/$ALTTPDRandoDir
	    shift_old_seeds
	    cd randomizers/ALttPDoorRandomizer
	    EnvIdentifier="alttpd"
	    setupPythonEnv
	    python -m pip install aenum fast-enum python-bps-continued aioconsole websockets colorama pyyaml --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
	    python DungeonRandomizer.py --rom "$ALTTPDRomPath" --shuffle full --outputpath $BaseRandoDir/current --suppress_spoiler
	    deactivate
	    cd ../../
	    SystemForAutolaunch=SNES
}
gs(){
	    BaseRandoDir=$BaseGameDir/$BaseGBADir/$GSRandoDir
	    shift_old_seeds
	    cd randomizers/GS-Randomizer
	    EnvIdentifier="gs"
	    setupPythonEnv
	    python -m pip install hjson --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
	    rm -f patched_*.gba patched_*.json
	    cp "$GSRomPath" ./GOLDEN_SUN_A_AGSE00.gba
	    sed "s/Seed: 42/Seed: $RANDOM/" /media/fat/Scripts/randomizers/jsons/GoldenSun.json > gs_seed.json
	    python randomizer.py gs_seed.json
	    rm GOLDEN_SUN_A_AGSE00.gba gs_seed.json
	    cp patched_*.gba $BaseRandoDir/current/
	    deactivate
	    cd ../../
	    SystemForAutolaunch=GBA
}
ladx(){
	    BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$LADXRandoDir
	    shift_old_seeds
	    cd randomizers/LADXR
	    "$PY" main.py --spoilerformat none "$LADXRomPath"
	    mv *.gbc $BaseRandoDir/current
	    SystemForAutolaunch="GAMEBOY" 
}
solarjetman(){
        BaseRandoDir=$BaseGameDir/$BaseNesDir/$SolarJetmanRandoDir
        shift_old_seeds
        EnvIdentifier="sj"
        setupPythonEnv
        python -m pip install sj-rando --cache-dir=/media/fat/Scripts/randomizers/taptorandomizetmp/
        build_options_flags_sj
        sj-rando $SJOptionsString --rompath "${SolarJetmanRom}"
        deactivate
        mv *.nes "$BaseRandoDir/current"
        SystemForAutolaunch="NES"
}
bof2(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$BOF2RandoDir
        shift_old_seeds
        cd randomizers/painsong/
        bof2_options
        cp "$BOF2RomPath" ./bof2.sfc
        "$PY" randomizer.py bof2.sfc "$bof2flags" "$RANDOM"
        rm bof2.sfc
        mv bof2.*.sfc "$BaseRandoDir/current/"
        cd ../../
        SystemForAutolaunch=SNES
}
wb3(){
        BaseRandoDir=$BaseGameDir/$BaseGenesisDir/$WB3RandoDir
        shift_old_seeds
        cd randomizers/wb3rando/
        wb3_options
        cp "$WB3RomPath" ./wb3.md
        # SRM's patcher has a latent list-management bug that makes a small
        # fraction of seeds fail to produce a ROM; retry with a fresh seed so
        # a launch almost always yields one.
        for (( attempt = 1; attempt <= 5; attempt++ )); do
                if "$PY" headless.py wb3.md "${wb3flags[@]}" --seed "$RANDOM" --outdir "$BaseRandoDir/current"; then
                        break
                fi
        done
        rm wb3.md
        cd ../../
        SystemForAutolaunch=Genesis
}
dw(){
        BaseRandoDir=$BaseGameDir/$BasePSXDir/$DW1RandoDir
        shift_old_seeds
        cd randomizers/digimonrando/
        dw_options
        cp "$DW1RomPath" ./dw.bin
        "$PY" digimon_randomize.py -settings "$dwsettings"
        mv dw.bin "$BaseRandoDir/current/"
        mv randomize*.log "$BaseRandoDir/current/" 2>/dev/null
        cd ../../
        SystemForAutolaunch=PSX
}
alttp-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$ALTTPRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$ALTTPPlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
dkc3-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$DKC3RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$DKC3PlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
cv64-a(){
        BaseRandoDir=$BaseGameDir/$BaseN64Dir/$CV64RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$CV64PlayerDir
        ArchipelagoFileEnding='.z64'
        archipelago_generate 
        SystemForAutolaunch="N64"
}
kdl3-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$KDL3RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$KDL3PlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
loz-a(){
        BaseRandoDir=$BaseGameDir/$BaseNesDir/$LOZRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$LOZPlayerDir
        ArchipelagoFileEnding='.nes'
        archipelago_generate 
        SystemForAutolaunch="NES"
}
l2-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$L2RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$L2PlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
mmbn3-a(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$MMBN3RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$MMBN3PlayerDir
        ArchipelagoFileEnding='.gba'
        archipelago_generate 
        SystemForAutolaunch="GBA"
}
oot-a(){
        BaseRandoDir=$BaseGameDir/$BaseN64Dir/$OOTRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$OOTPlayerDir
        ArchipelagoFileEnding='.z64'
        archipelago_generate
        SystemForAutolaunch="N64"
}
pokee-a(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$PokeERandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$PokeEPlayerDir
        ArchipelagoFileEnding='.gba'
        archipelago_generate 
        SystemForAutolaunch="GBA"
}
pokerb-a(){
        BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$PokeRBRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$PokeRBPlayerDir
        ArchipelagoFileEnding='.gb'
        archipelago_generate 
        SystemForAutolaunch="GAMEBOY"
}
smw-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$SMWRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SMWPlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
smz3-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$SMZ3RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SMZ3PlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
soe-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$SOERandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SOEPlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
sm-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$SMRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SMPlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
         SystemForAutolaunch="SNES"
}
yoshi-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$SMW2RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SMW2PlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
yugioh06-a(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$YGORandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$YGOPlayerDir
        ArchipelagoFileEnding='.gba'
        archipelago_generate 
        SystemForAutolaunch="GBA"
}
zillion-a(){
        BaseRandoDir=$BaseGameDir/$BaseSMSDir/$ZillionRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$ZillionPlayerDir
        ArchipelagoFileEnding='.sms'
        archipelago_generate 
        SystemForAutolaunch="SMS"
}
earthbound-a(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$EarthBoundRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$EarthBoundPlayerDir
        ArchipelagoFileEnding='.sfc'
        archipelago_generate 
        SystemForAutolaunch="SNES"
}
mm2-a(){
        BaseRandoDir=$BaseGameDir/$BaseNesDir/$MM2RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$MM2PlayerDir
        ArchipelagoFileEnding='.nes'
        archipelago_generate 
        SystemForAutolaunch="NES"
}
mm3-a(){
        BaseRandoDir=$BaseGameDir/$BaseNesDir/$MM3RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$MM3PlayerDir
        ArchipelagoFileEnding='.nes'
        archipelago_generate 
        SystemForAutolaunch="NES"
}
cvcotm-a(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$CVCOTMRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$CVCOTMPlayerDir
        ArchipelagoFileEnding='.gba'
        archipelago_generate 
        SystemForAutolaunch="GBA"
}
marioland2-a(){
        BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$SML2RandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$SML2PlayerDir
        ArchipelagoFileEnding='.gb'
        archipelago_generate 
        SystemForAutolaunch="GAMEBOY"
}
mlss-a(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$MLSSRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$MLSSPlayerDir
        ArchipelagoFileEnding='.gba'
        archipelago_generate 
        SystemForAutolaunch="GBA"
}
gl-a(){
        BaseRandoDir=$BaseGameDir/$BaseN64Dir/$GLRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$GLPlayerDir
        ArchipelagoFileEnding='.z64'
        archipelago_generate 
        SystemForAutolaunch="N64"
}
bombermanhero-a(){
        BaseRandoDir=$BaseGameDir/$BaseN64Dir/$BombermanHeroRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$BombermanHeroPlayerDir
        ArchipelagoFileEnding='.z64'
        archipelago_generate
        SystemForAutolaunch="N64"
}
pokemoncrystal-a(){
        BaseRandoDir=$BaseGameDir/$BaseGameboyDir/$PokemonCrystalRandoDir
        shift_old_seeds
        ArchipelagoPlayerDir=$BaseYamlDir/$PokemonCrystalPlayerDir
        ArchipelagoFileEnding='.gbc'
        archipelago_generate
        SystemForAutolaunch="GAMEBOY"
}
dq3(){
        BaseRandoDir=$BaseGameDir/$BaseSnesDir/$DQ3RandoDir
        shift_old_seeds
        mkdir -p $RandomizerBasedir/dq3hf/dev/
        echo "$DQ3RomPath" > $RandomizerBasedir/dq3hf/dev/path.txt
        cd $RandomizerBasedir/dq3hf
        "$PY" $RandomizerBasedir/dq3hf/randomizer.py
        cp $DQ3RomPath $BaseRandoDir/current/$RANDOM.sfc
        files=($BaseRandoDir/current/*.sfc)
        $RandomizerBasedir/dq3hf/asar/asar --fix-checksum=off --no-title-check "$RandomizerBasedir/dq3hf/asar/patch.asm" "${files[0]}"
        rm $RandomizerBasedir/dq3hf/asar/patch_r.asm
        cd /media/fat/Scripts/
        SystemForAutolaunch="SNES"
}
cotm(){
        BaseRandoDir=$BaseGameDir/$BaseGBADir/$COTMRandoDir
        shift_old_seeds
        seed=$RANDOM
        cp $COTMRomPath $BaseRandoDir/current/$seed.gba
        files=($BaseRandoDir/current/*.gba)
        cd $RandomizerBasedir/cotm-randomizer/Program/
        rm seed.txt
        echo "$seed"> seed.txt 
        cotm_options
        rando "${files[0]}" headless
        cd /media/fat/Scripts
        SystemForAutolaunch="GBA"
}
plain_menu(){
        local tags=("$@")
        local n=0 i input idx
        for ((i=0; i<${#tags[@]}; i+=2)); do
                n=$((n+1))
                echo "$n) ${tags[i+1]}  [${tags[i]}]"
        done
        printf "Select [1-%d]: " "$n"
        read -r input || true
        if [[ "$input" =~ ^[0-9]+$ ]] && [ "$input" -ge 1 ] && [ "$input" -le "$n" ]; then
                idx=$(( (input-1)*2 ))
                choice="${tags[$idx]}"
        else
                choice=""
        fi
}

call_menu(){

        items=(solarjetman "Solar Jetman NES (akerasi)"
               alttp-a "A Link to the Past SNES (Archipelago)"
               dkc3-a "Donkey Kong Country 3 SNES (Archipelago)"
               cv64-a "Castlevania 64 (Archipelago)"
               kdl3-a "Kirby's Dream Land 3 (Archipelago)"
               loz-a "The Legend of Zelda NES (Archipelago)"
               l2-a "Lufia 2 Ancient Caves SNES (Archipelago)"
               mmbn3-a "Mega Man Battle Network 3 GBA (Archipelago)"
               oot-a "Ocarina of Time N64 (Archipelago)"
               pokee-a "Pokemon Emerald GBA (Archipelago)"
               pokerb-a "Pokemon Red/Blue GB (Archipelago)"
               sm-a "Super Metroid SNES (Archipelago)"
               smw-a "Super Mario World SNES (Archipelago)"
               soe-a "Secret of Evermore SNES (Archipelago)"
               smz3-a "Super Metroid/A Link to the Past Combo SNES (Archipelago)"
               yoshi-a "Yoshi's Island SNES (Archipelago)"
               yugioh06-a "YuGiOh Ultimate Masters 2006 GBA (Archipelago)"
               zillion-a "Zillion SMS (Archipelago)"
               earthbound-a "EarthBound SNES (Archipelago)"
               mm2-a "Mega Man 2 NES (Archipelago)"
               mm3-a "Mega Man 3 NES (Archipelago)"
               cvcotm-a "Castlevania Circle of the Moon GBA (Archipelago)"
               marioland2-a "Super Mario Land 2 GB (Archipelago)"
               mlss-a "Mario & Luigi Superstar Saga GBA (Archipelago)"
               gl-a "Gauntlet Legends N64 (Archipelago)"
               bombermanhero-a "Bomberman Hero N64 (Archipelago)"
               pokemoncrystal-a "Pokemon Crystal GBC (Archipelago)"
               dq3 "Dragon's Quest 3 Super Famicom (cleartonic)"
               cotm "Circle of the Moon (calm-palm)"
               ar "Actraiser Randomizer (Osteoclave)"
               bof3vv "Breath of Fire 3 PSX (Abyssonym)"
               dw "Digimon World PS1 (Challener)"
               bof2 "Breath of Fire II SNES (Painsong)"
               ffl2 "Final Fantasy Legend 2 GB (Abyssonym)"
               fft "Final Fantasy Tactics PSX (Abyssonym)"
               tw "Lufia 2 SNES (Abyssonym)"
               ffl3 "Final Fantasy Legend 3 GB (Abyssonym)"
               mg "Metal Gear MSX (Wijnen)"
               landstalker "Landstalker Genesis (Dinopony)"
               alundra "Alundra PSX (Dinopony)"
               sacred "Sacred Stones GBA (mainsqu33ze)"
               wb3 "Wonder Boy in Monster World Genesis (dethwing)"
               sr "Shadowrun SNES (Osteoclave)"
               alttp-door "A Link To The Past Door Randomizer SNES (aerinon)"
               ladx "Link's Awakening DX (daid)"
               gs "Golden Sun GBA (Valyssa)"
               mn64 "Mystical Ninja N64 (Abyssonym, slow ~1hr)"
               megaman "Mega Man NES (avvie)")

        if [ -n "$SSH_CONNECTION" ] || [ -n "$SSH_TTY" ]; then
                # Over SSH: draw the dialog on the SSH terminal itself.
                if [ -t 0 ] && [ -t 1 ]; then
                        choice=$(dialog --title "TapToRandomize Launcher" \
                                         --menu "Select a randomizer to launch" 50 90 999 "${items[@]}")
                else
                        plain_menu "${items[@]}"
                fi
        elif [ -w /dev/tty2 ]; then
                # Local console: original behaviour (draw on tty2).
                choice=$(dialog --title "TapToRandomize Launcher" \
                                 --menu "Select a randomizer to launch" 50 90 999 "${items[@]}" \
                                 2>&1 >/dev/tty2)
        else
                plain_menu "${items[@]}"
        fi
        case $choice in
                solarjetman) solarjetman ;; 
                alttp-a) alttp-a ;; 
                dkc3-a) dkc3-a ;;
                cv64-a) cv64-a ;;
                kdl3-a) kdl3-a ;;
                loz-a) loz-a ;;     
                l2-a) l2-a ;;
                mmbn3-a) mmbn3-a ;;
                oot-a) oot-a ;;
                pokee-a) pokee-a ;;
                pokerb-a) pokerb-a ;;    
                smw-a) smw-a ;;
                smz3-a) smz3-a ;;
                soe-a) soe-a ;;
                sm-a) sm-a ;;
                yoshi-a) yoshi-a ;;  
                yugioh06-a) yugioh06-a ;;
                zillion-a) zillion-a ;;
                earthbound-a) earthbound-a ;;
                mm2-a) mm2-a ;;
                mm3-a) mm3-a ;;
                cvcotm-a) cvcotm-a ;;
                marioland2-a) marioland2-a ;;
                mlss-a) mlss-a ;;
                gl-a) gl-a ;;
                bombermanhero-a) bombermanhero-a ;;
                pokemoncrystal-a) pokemoncrystal-a ;;
                dq3) dq3 ;;
                cotm) cotm ;;
                ar) ar ;;
                bof3vv) bof3vv ;;
                bof2) bof2 ;;
                ffl2) ffl2 ;;
                fft) fft ;;
                tw) tw ;;
                ffl3) ffl3 ;;
                mg) mg ;;
                landstalker) landstalker ;;
                alundra) alundra ;;
                sacred) sacred ;;
                wb3) wb3 ;;
                sr) sr ;;
                alttp-door) alttp-door ;;
                ladx) ladx ;;
                gs) gs ;;
                mn64) mn64 ;;
                megaman) megaman ;;
                dw) dw ;;
                *) clear
                exit 0 ;;
        esac
        autoload=1
        clear # clear after user pressed Cancel
        
}
case $1 in
        solarjetman) solarjetman ;;
        alttp-a) alttp-a ;;
        dkc3-a) dkc3-a ;;
        cv64-a) cv64-a ;;
        kdl3-a) kdl3-a ;;
        loz-a) loz-a ;;
        l2-a) l2-a ;;
        mmbn3-a) mmbn3-a ;;
        oot-a) oot-a ;;
        pokee-a) pokee-a ;;
        pokerb-a) pokerb-a ;;    
        smw-a) smw-a ;;
        smz3-a) smz3-a ;;
        soe-a) soe-a ;;
        sm-a) sm-a ;;
        yoshi-a) yoshi-a ;;  
        yugioh06-a) yugioh06-a ;;
        zillion-a) zillion-a ;;
        earthbound-a) earthbound-a ;;
        mm2-a) mm2-a ;;
        mm3-a) mm3-a ;;
        cvcotm-a) cvcotm-a ;;
        marioland2-a) marioland2-a ;;
        mlss-a) mlss-a ;;
        gl-a) gl-a ;;
        bombermanhero-a) bombermanhero-a ;;
        pokemoncrystal-a) pokemoncrystal-a ;;
        dq3) dq3 ;;
        cotm) cotm ;;
        ar) ar ;;
        bof3vv) bof3vv ;;
        bof2) bof2 ;;
        ffl2) ffl2 ;;
        fft) fft ;;
        tw) tw ;;
        ffl3) ffl3 ;;
        mg) mg ;;
        mn64) mn64 ;;
        landstalker) landstalker ;;
        alundra) alundra ;;
        sacred) sacred ;;
        wb3) wb3 ;;
        sr) sr ;;
        alttp-door) alttp-door ;;
        gs) gs ;;
        ladx) ladx ;;
        megaman) megaman ;;
        dw) dw ;;
        *) call_menu ;;
        #No valid argument entered, start up the menu if we can
esac
if [ "$2" == "autoload" ]; then
        autoload=1
fi
if [ -n "${autoload:-}" ]; then
        "$RandomizerBasedir/mbc" load_rom "$SystemForAutolaunch" $BaseRandoDir/current/*
fi
