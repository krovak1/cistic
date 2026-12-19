# Changelog

## 1.6.1
- Windows: oprava názvu „ÄŒistiÄ“ v instalátoru, nabídce Start a na ploše; rozbité zástupce z 1.6.0 instalátor odstraní

## 1.6.0
- **Verze pro Windows 10/11:** instalátor a portable ZIP, stejný vzhled i funkce jako na Linuxu
  - Úklid: koš, dočasné soubory, miniatury, prohlížeče, aplikace, vývoj, hry; systémové položky (Windows Update, výpisy paměti, DISM…) přes UAC
  - Nástroje: spouštění jako ve Správci úloh, odinstalace programů a aplikací z Microsoft Store
  - Plánované čištění přes Plánovač úloh, oznámení, spouštění po přihlášení, `cistic-cli.exe` pro terminál
  - Duplicity přeskočí složky Windows a Program Files a soubory uložené jen na OneDrivu
- Oprava: stránka Disk po skenování shodila aplikaci (`unhashable type: 'QTreeWidgetItem'`)
- Oprava: `--analyze` končilo chybou `KeyError: 'pycache'`
- Oprava: oříznuté tlačítko Vyčistit v pokročilém režimu
- Neošetřená chyba už aplikaci nezavře, zapíše se do `error.log`; dialogy mají česká tlačítka

## 1.5.0
- Nová ikona, přepracovaný postranní panel, oznámení místo dialogů, klávesové zkratky, pozdrav v Úklidu

## 1.4.0
- Úklid: skupiny Vývoj a Hry, 62 položek, hledání, Doporučené / Vybrat vše / Zrušit výběr, skrytí prázdných
- Nastavení: potvrzení, stáří dočasných souborů, jednotky, spouštění do lišty, vyloučené složky

## 1.3.x
- Přejmenováno na Čistič (balíček `cistic`), oprava vzhledu Úklidu, oprava `int('(none)')`

## 1.2.x
- Zrychlená analýza (paralelně), oprava zamrzání v Nástroje → Aplikace

## 1.0 – 1.2
- Hledání duplicit (název, velikost, datum, obsah, podobné obrázky), Úklid, mapa disku, správce spouštění a aplikací,
  plánované čištění, historie, čeština/angličtina, ikona v liště
