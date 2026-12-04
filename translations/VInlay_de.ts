<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="de_DE" sourcelanguage="en">
<context>
    <name>App::Property</name>
    <message>
        <location filename="../VInlayCore.py" line="889"/>
        <source>Role in the V-Inlay (do not change)</source>
        <translation>Rolle im V-Inlay (nicht ändern)</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1334"/>
        <source>All settings (JSON)</source>
        <translation>Alle Einstellungen (JSON)</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1336"/>
        <source>CAM jobs (pocket, plug)</source>
        <translation>CAM-Jobs (Tasche, Stempel)</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1337"/>
        <source>Source geometry of the jobs</source>
        <translation>Quellgeometrie der Jobs</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1338"/>
        <source>Source (if selection)</source>
        <translation>Quelle (wenn Auswahl)</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1339"/>
        <source>Source</source>
        <translation>Quelle</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1340"/>
        <source>Size of the logo</source>
        <translation>Grösse des Logos</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1341"/>
        <source>Pocket depth</source>
        <translation>Taschentiefe</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1342"/>
        <source>Glue gap</source>
        <translation>Leimspalt</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1343"/>
        <source>Surface gap</source>
        <translation>Oberflächenspalt</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1344"/>
        <source>Fit adjustment</source>
        <translation>Passungskorrektur</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1345"/>
        <source>Insertion depth of the plug</source>
        <translation>Eintauchtiefe des Stempels</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1346"/>
        <source>Plug height</source>
        <translation>Stempelhöhe</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1347"/>
        <source>Plug smaller per side</source>
        <translation>Stempel pro Seite kleiner</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1349"/>
        <source>Clearing tool</source>
        <translation>Ausräumfräser</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1350"/>
        <source>Result of the check</source>
        <translation>Ergebnis der Prüfung</translation>
    </message>
</context>
<context>
    <name>VInlay</name>
    <message>
        <location filename="../VInlayCore.py" line="56"/>
        <location filename="../VInlayGui.py" line="1360"/>
        <source>Pocket</source>
        <translation>Tasche</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="56"/>
        <location filename="../VInlayGui.py" line="1360"/>
        <source>Plug</source>
        <translation>Stempel</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="420"/>
        <source>{n} text element(s) ignored - convert text to paths first.</source>
        <translation>{n} Text-Element(e) ignoriert – Text zuerst in Pfade umwandeln.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="422"/>
        <source>{n} &lt;use&gt; element(s) ignored.</source>
        <translation>{n} &lt;use&gt;-Element(e) ignoriert.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="424"/>
        <source>{n} element(s) without fill (outline only) ignored.</source>
        <translation>{n} Element(e) ohne Füllung (nur Kontur) ignoriert.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="426"/>
        <source>No filled shapes found in the SVG.</source>
        <translation>In der SVG wurden keine gefüllten Formen gefunden.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="436"/>
        <source>Nothing selected.</source>
        <translation>Nichts ausgewählt.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="454"/>
        <source>The selection contains no faces or closed outlines.</source>
        <translation>Die Auswahl enthält keine Flächen oder geschlossenen Konturen.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="464"/>
        <source>The V-bit angle must be between 5 and 150 degrees.</source>
        <translation>Der V-Bit-Winkel muss zwischen 5 und 150 Grad liegen.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="466"/>
        <source>The V-bit tip must not be negative.</source>
        <translation>Die V-Bit-Spitze darf nicht negativ sein.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="468"/>
        <source>The pocket depth must be greater than 0.</source>
        <translation>Die Taschentiefe muss grösser als 0 sein.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="470"/>
        <source>Gaps must not be negative.</source>
        <translation>Spalte dürfen nicht negativ sein.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="472"/>
        <source>The glue gap must be smaller than the pocket depth.</source>
        <translation>Der Leimspalt muss kleiner als die Taschentiefe sein.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="500"/>
        <source>Insertion depth of the plug: {t:.2f} mm
Plug smaller per side by: {o:.3f} mm
Plug height (cutting depth plug): {h:.2f} mm
V-bit width at the surface: base board {wd:.3f} mm, plug {wh:.3f} mm
Corner radius: {r:.2f} mm
V-bit stepover: {so:.0f} % (auto {sa} %), max. ridge {rg:.2f} mm</source>
        <translation>Eintauchtiefe des Stempels: {t:.2f} mm
Stempel pro Seite kleiner um: {o:.3f} mm
Stempelhöhe (Frästiefe Stempel): {h:.2f} mm
V-Bit-Breite an der Oberfläche: Grundholz {wd:.3f} mm, Stempel {wh:.3f} mm
Eckenradius: {r:.2f} mm
V-Bit-Bahnabstand: {so:.0f} % (auto {sa} %), Restgrat max. {rg:.2f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="716"/>
        <source>Tool library not readable: {e}</source>
        <translation>Werkzeugbibliothek nicht lesbar: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="732"/>
        <source>Tool {id} not found ({e}), using custom values.</source>
        <translation>Werkzeug {id} nicht gefunden ({e}), verwende eigene Werte.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="861"/>
        <source>TOO CLOSE</source>
        <translation>ZU NAH</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="862"/>
        <source>  {op}: distance to contour {dist:.3f} mm (target {soll:.3f}) {flag}</source>
        <translation>  {op}: Abstand zur Kontur {dist:.3f} mm (soll {soll:.3f}) {flag}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="867"/>
        <source>  WARNING: {n} spot(s) on the floor with ridges &gt; {tol:.2f} mm ({a:.1f} mm²), e.g. at X{x:.1f} Y{y:.1f}</source>
        <translation>  ACHTUNG: {n} Stelle(n) am Boden mit Restgrat &gt; {tol:.2f} mm ({a:.1f} mm²), z.B. bei X{x:.1f} Y{y:.1f}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="869"/>
        <source>  Floor: no ridge higher than {tol:.2f} mm</source>
        <translation>  Boden: kein Restgrat höher als {tol:.2f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="971"/>
        <source>V-bit {a:g}° x {t:g} mm</source>
        <translation>V-Bit {a:g}° x {t:g} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="979"/>
        <source>End mill {d:g} mm</source>
        <translation>Schaftfräser {d:g} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1038"/>
        <source>Job display: {e}</source>
        <translation>Job-Darstellung: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1048"/>
        <source>Operation display: {e}</source>
        <translation>Operations-Darstellung: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1055"/>
        <source>Tool display: {e}</source>
        <translation>Werkzeug-Darstellung: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1095"/>
        <location filename="../VInlayCore.py" line="1120"/>
        <source>{name} {kind} model</source>
        <translation>{name} {kind} Modell</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1152"/>
        <source>{kind} clearing</source>
        <translation>{kind} Ausräumen</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1177"/>
        <source>{kind} V-bit walls and rest</source>
        <translation>{kind} V-Bit Wände und Reste</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1245"/>
        <source>{tc}: feed rate {f:.0f} mm/min is above the machine limit, limited to {m:.0f} mm/min.</source>
        <translation>{tc}: Vorschub {f:.0f} mm/min liegt über der Maschinengrenze, begrenzt auf {m:.0f} mm/min.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1248"/>
        <source>{tc}: plunge rate {f:.0f} mm/min is above the Z limit of the machine, limited to {m:.0f} mm/min.</source>
        <translation>{tc}: Eintauchvorschub {f:.0f} mm/min liegt über der Z-Grenze der Maschine, begrenzt auf {m:.0f} mm/min.</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1267"/>
        <source>Job cleanup: {e}</source>
        <translation>Job-Aufräumen: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1395"/>
        <source>Selection: </source>
        <translation>Auswahl: </translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1398"/>
        <source>SVG file not found: </source>
        <translation>SVG-Datei nicht gefunden: </translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1411"/>
        <source>The cutting edge height of the V-bit ({ceh:.2f} mm) is smaller than the cutting depth ({dep:.2f} mm).</source>
        <translation>Die Schneidenhöhe des V-Bits ({ceh:.2f} mm) ist kleiner als die Frästiefe ({dep:.2f} mm).</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1415"/>
        <source>{n} spot(s) of the graphic are too fine for the V-bit and are cut away ({a:.1f} mm²).</source>
        <translation>{n} Stelle(n) der Grafik sind zu fein für den V-Bit und werden weggeschnitten ({a:.1f} mm²).</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1417"/>
        <source>{n} gap(s) in the graphic are narrower than the V-bit and are filled ({a:.1f} mm²).</source>
        <translation>{n} Lücke(n) in der Grafik sind schmaler als der V-Bit und werden gefüllt ({a:.1f} mm²).</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1434"/>
        <source>{name} source geometry</source>
        <translation>{name} Quellgeometrie</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1463"/>
        <source>Computing {op} ...</source>
        <translation>Berechne {op} ...</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1468"/>
        <source>{op}: no toolpaths - the cutter fits nowhere, operation deactivated</source>
        <translation>{op}: keine Bahnen – der Fräser passt nirgends hinein, Operation deaktiviert</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1474"/>
        <source>Checking {job} ...</source>
        <translation>Prüfe {job} ...</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1495"/>
        <source>{a:g}°, tip {t:g} mm</source>
        <translation>{a:g}°, Spitze {t:g} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1497"/>
        <source>none</source>
        <translation>keiner</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1501"/>
        <source>Pocket {a:g} mm, plug {b:g} mm</source>
        <translation>Tasche {a:g} mm, Stempel {b:g} mm</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1503"/>
        <source>Notes:</source>
        <translation>Hinweise:</translation>
    </message>
    <message>
        <location filename="../VInlayCore.py" line="1511"/>
        <source>Done in {s:.0f} s</source>
        <translation>Fertig in {s:.0f} s</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="197"/>
        <location filename="../VInlayGui.py" line="380"/>
        <location filename="../VInlayGui.py" line="660"/>
        <location filename="../VInlayGui.py" line="828"/>
        <source>Invalid input</source>
        <translation>Ungültige Eingabe</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="273"/>
        <source>Plug (flipped)</source>
        <translation>Stempel (umgedreht)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="274"/>
        <location filename="../VInlayGui.py" line="664"/>
        <source>Base board</source>
        <translation>Grundholz</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="385"/>
        <source>Logo from above, as it remains standing on the plug (mirrored), {w:.0f} x {h:.0f} mm</source>
        <translation>Logo von oben, wie es als Stempel stehen bleibt (gespiegelt), {w:.0f} x {h:.0f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="455"/>
        <source>Corners in the logo: r = {r:.2f} mm</source>
        <translation>Ecken im Logo: r = {r:.2f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="456"/>
        <source>(minimum set by V-bit)</source>
        <translation>(Minimum durch V-Bit)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="456"/>
        <source>(minimum {r:.2f} mm)</source>
        <translation>(Minimum {r:.2f} mm)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="665"/>
        <source>Plug board</source>
        <translation>Stempelbrett</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="674"/>
        <source>{name}: cut to {w:.0f} x {h:.0f} x {t:.0f} mm</source>
        <translation>{name}: Zuschnitt {w:.0f} x {h:.0f} x {t:.0f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="679"/>
        <source>Margin = wood around the logo, the logo is cut as a pocket</source>
        <translation>Rand = Holz rund um das Logo, das Logo wird als Tasche gefräst</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="680"/>
        <source>light = saw zone (milled down), dash-dot = saw off the clamping margin here</source>
        <translation>hell = Sägezone (abgefräst), strichpunktiert = hier Spannrand absägen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="714"/>
        <location filename="../VInlayGui.py" line="715"/>
        <source>Saw zone</source>
        <translation>Sägezone</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="730"/>
        <source>Margin</source>
        <translation>Rand</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="730"/>
        <source>Clamping margin</source>
        <translation>Spannrand</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="757"/>
        <source>Thickness</source>
        <translation>Dicke</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="759"/>
        <source>Front view (thickness exaggerated)</source>
        <translation>Vorderansicht (Dicke überhöht)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="927"/>
        <source>End mill Ø {d:g} mm</source>
        <translation>Schaftfräser Ø {d:g} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="931"/>
        <source>Channel 3 mm</source>
        <translation>Kanal 3 mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="932"/>
        <source>Channel 2 mm</source>
        <translation>Kanal 2 mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="933"/>
        <source>sharp corner</source>
        <translation>spitze Ecke</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="936"/>
        <source>End mill ({so:.0f} % stepover)</source>
        <translation>Schaftfräser ({so:.0f} % Bahnabstand)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="937"/>
        <source>V-bit ({so:.0f} % stepover)</source>
        <translation>V-Bit ({so:.0f} % Bahnabstand)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="948"/>
        <source>V-bit and end mill</source>
        <translation>V-Bit und Schaftfräser</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="948"/>
        <location filename="../VInlayGui.py" line="1365"/>
        <source>V-bit only</source>
        <translation>Nur V-Bit</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="957"/>
        <source>
Note: corner radius smaller than the V-bit allows - {r:.2f} mm is used.</source>
        <translation>
Hinweis: Eckenradius kleiner als der V-Bit erlaubt – es wird {r:.2f} mm verwendet.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="959"/>
        <source>V-bit width at top: pocket {wd:.3f} mm, plug {wh:.3f} mm   |   corner radius {r:.2f} mm
V-bit stepover {so:.0f} % (auto {sa} %), max. ridge {rg:.2f} mm</source>
        <translation>V-Bit-Breite oben: Tasche {wd:.3f} mm, Stempel {wh:.3f} mm   |   Eckenradius {r:.2f} mm
V-Bit-Bahnabstand {so:.0f} % (auto {sa} %), Restgrat max. {rg:.2f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="982"/>
        <source>Edit V-Inlay</source>
        <translation>V-Inlay bearbeiten</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="982"/>
        <source>Create V-Inlay</source>
        <translation>V-Inlay erstellen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1001"/>
        <source>Inlay settings</source>
        <translation>Inlay-Einstellungen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1011"/>
        <source>Logo and inlay</source>
        <translation>Logo und Inlay</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1012"/>
        <source>Tools</source>
        <translation>Werkzeuge</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1013"/>
        <source>Output</source>
        <translation>Ausgabe</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1018"/>
        <source>Update</source>
        <translation>Aktualisieren</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1018"/>
        <source>Create</source>
        <translation>Erstellen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1019"/>
        <source>Cancel</source>
        <translation>Abbrechen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1020"/>
        <source>Defaults</source>
        <translation>Standardwerte</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1036"/>
        <source>g  glue gap</source>
        <translation>g  Leimspalt</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1037"/>
        <source>Fit adjustment</source>
        <translation>Passungskorrektur</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1038"/>
        <source>α  V-bit angle</source>
        <translation>α  V-Bit-Winkel</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1039"/>
        <source>V-bit tip</source>
        <translation>V-Bit-Spitze</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1041"/>
        <source>Glue gap: distance plug tip - pocket floor</source>
        <translation>Leimspalt: Abstand Stempelspitze – Taschenboden</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1042"/>
        <source>Surface gap: distance plug board - base board</source>
        <translation>Oberflächenspalt: Abstand Stempelbrett – Grundholz</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1043"/>
        <source>Depth of the pocket in the base board</source>
        <translation>Tiefe der Tasche im Grundholz</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1044"/>
        <source>+ = plug smaller all round (looser), - = tighter</source>
        <translation>+ = Stempel rundum kleiner (lockerer), – = strenger</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1045"/>
        <source>Tip angle of the V-bit (also in the Tools tab)</source>
        <translation>Spitzenwinkel des V-Bits (auch im Reiter Werkzeuge)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1046"/>
        <source>Width of the V-bit tip (also in the Tools tab)</source>
        <translation>Breite der V-Bit-Spitze (auch im Reiter Werkzeuge)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1071"/>
        <source>&lt;b&gt;Calculated&lt;/b&gt;</source>
        <translation>&lt;b&gt;Berechnet&lt;/b&gt;</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1077"/>
        <source>Insertion depth = D - g</source>
        <translation>Eintauchtiefe = D – g</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1077"/>
        <source>Plug height = t + s</source>
        <translation>Stempelhöhe = t + s</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1077"/>
        <source>Plug smaller per side</source>
        <translation>Stempel kleiner je Seite</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1178"/>
        <source>SVG file</source>
        <translation>SVG-Datei</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1179"/>
        <source>Selected objects</source>
        <translation>Ausgewählte Objekte</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1183"/>
        <source>Source</source>
        <translation>Quelle</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1194"/>
        <source>Size of the logo in percent of the original size in the SVG file. On the right you see how large the logo becomes.</source>
        <translation>Grösse des Logos in Prozent der Originalgrösse aus der SVG-Datei. Rechts siehst du, wie gross das Logo damit wird.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1199"/>
        <source>Logo size</source>
        <translation>Grösse des Logos</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1201"/>
        <source>as V-bit</source>
        <translation>wie V-Bit</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1202"/>
        <source>Rounding of all corners in the logo. It cannot be smaller than the V-bit allows (half the V-bit width at the surface). Larger values round the logo further: softer shapes, more robust fit, fewer fine details.</source>
        <translation>Rundung aller Ecken im Logo. Kleiner als durch den V-Bit vorgegeben geht nicht (halbe V-Bit-Breite an der Oberfläche). Grössere Werte runden das Logo zusätzlich ab: weichere Formen, robustere Passung, weniger feine Details.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1219"/>
        <source>Custom values</source>
        <translation>Eigene Werte</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1224"/>
        <source>Tool</source>
        <translation>Werkzeug</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1226"/>
        <source>Tip angle</source>
        <translation>Spitzenwinkel</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1227"/>
        <source>Tip width</source>
        <translation>Spitzenbreite</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1228"/>
        <source>Shank diameter</source>
        <translation>Schaftdurchmesser</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1230"/>
        <source>Diameter</source>
        <translation>Durchmesser</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1232"/>
        <source>Number of cutting edges. Comes from the tool library if it is stored there.</source>
        <translation>Anzahl Schneiden. Wird aus der Werkzeugbibliothek übernommen, wenn sie dort hinterlegt ist.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1234"/>
        <source>Flutes</source>
        <translation>Schneiden</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1237"/>
        <source>Spindle speed</source>
        <translation>Drehzahl</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1235"/>
        <source>rpm</source>
        <translation>U/min</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1240"/>
        <source>Feed rate</source>
        <translation>Vorschub</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1246"/>
        <source>mm/tooth</source>
        <translation>mm/Zahn</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1247"/>
        <source>Chip load = feed rate / (spindle speed x flutes). Entering a value sets the feed rate. Too small a chip load burns the wood and dulls the cutter, too large a chip load breaks it.</source>
        <translation>Zahnvorschub = Vorschub / (Drehzahl × Schneiden). Eine Eingabe setzt den Vorschub. Ein zu kleiner Zahnvorschub verbrennt das Holz und macht den Fräser stumpf, ein zu grosser bricht ihn.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1258"/>
        <source>Chip load</source>
        <translation>Zahnvorschub</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1259"/>
        <source>Plunge rate</source>
        <translation>Eintauchen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1260"/>
        <source>Step down</source>
        <translation>Zustellung</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1261"/>
        <source>Stepover</source>
        <translation>Bahnabstand</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1261"/>
        <source>automatic</source>
        <translation>automatisch</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1299"/>
        <location filename="../VInlayGui.py" line="1304"/>
        <source>from tool library</source>
        <translation>aus der Werkzeugbibliothek</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1302"/>
        <source>usual in wood: {a:.2f}-{b:.2f}</source>
        <translation>üblich in Holz: {a:.2f}–{b:.2f}</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1306"/>
        <source>(low: risk of burning)</source>
        <translation>(tief: Gefahr von Brandspuren)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1308"/>
        <source>(high)</source>
        <translation>(hoch)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1316"/>
        <source>V-bit (walls and remaining areas)</source>
        <translation>V-Bit (Wände und Restflächen)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1317"/>
        <source>Also use a clearing tool</source>
        <translation>Zusätzlich einen Ausräumfräser verwenden</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1318"/>
        <source>An end mill clears large areas quickly, the V-bit then only cuts the walls and the narrow spots.</source>
        <translation>Ein Schaftfräser räumt grosse Flächen schnell aus, der V-Bit fährt danach nur noch die Wände und die engen Stellen.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1325"/>
        <location filename="../VInlayGui.py" line="1354"/>
        <source>Clearing tool (end mill)</source>
        <translation>Ausräumfräser (Schaftfräser)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1327"/>
        <source>Same clearing tool for pocket and plug</source>
        <translation>Gleicher Ausräumfräser für Tasche und Stempel</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1328"/>
        <source>Uncheck to use a different end mill for the plug, e.g. a larger one for the large area around the logo.</source>
        <translation>Abwählen, um für den Stempel einen anderen Schaftfräser zu verwenden, z.B. einen grösseren für die grosse Fläche um das Logo.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1332"/>
        <source>Clearing tool for the plug (end mill)</source>
        <translation>Ausräumfräser für den Stempel (Schaftfräser)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1355"/>
        <source>Clearing tool for the pocket (end mill)</source>
        <translation>Ausräumfräser für die Tasche (Schaftfräser)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1358"/>
        <source>Estimated machining time (approx.)</source>
        <translation>Geschätzte Fräszeit (ca.)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1360"/>
        <source>Total</source>
        <translation>Total</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1365"/>
        <source>With end mill</source>
        <translation>Mit Schaftfräser</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1443"/>
        <source>All details of the graphic can be cut with this V-bit.</source>
        <translation>Alle Details der Grafik lassen sich mit diesem V-Bit fräsen.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1447"/>
        <source>{n} spot(s) are too fine for the V-bit and are cut away (red, {a:.1f} mm²).</source>
        <translation>{n} Stelle(n) sind zu fein für den V-Bit und werden weggeschnitten (rot, {a:.1f} mm²).</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1450"/>
        <source>{n} gap(s) are narrower than the V-bit and are filled (blue, {a:.1f} mm²).</source>
        <translation>{n} Lücke(n) sind schmaler als der V-Bit und werden gefüllt (blau, {a:.1f} mm²).</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1454"/>
        <source>Searching for the size without loss of detail ...</source>
        <translation>Suche die Grösse ohne Detailverlust ...</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1461"/>
        <source>set the corner radius back to &quot;as V-bit&quot;</source>
        <translation>den Eckenradius wieder auf „wie V-Bit“ stellen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1466"/>
        <source>make the logo at least {w:.0f} mm wide ({pct:.0f} %)</source>
        <translation>das Logo mindestens {w:.0f} mm breit machen ({pct:.0f} %)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1469"/>
        <source>make the logo at least {w:.0f} mm wide</source>
        <translation>das Logo mindestens {w:.0f} mm breit machen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1471"/>
        <source>use a V-bit of at most {a:.0f}° (same tip)</source>
        <translation>einen V-Bit mit höchstens {a:.0f}° verwenden (gleiche Spitze)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1473"/>
        <source>Tip: to keep all details, {tips}.</source>
        <translation>Tipp: Damit keine Details verloren gehen, {tips}.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1474"/>
        <source> or </source>
        <translation> oder </translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1476"/>
        <source>Even at eight times the size details would be lost.</source>
        <translation>Auch bei achtfacher Grösse gingen noch Details verloren.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1502"/>
        <source>No estimate possible: {e}</source>
        <translation>Keine Schätzung möglich: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1523"/>
        <source>Load an SVG file first for the estimate. FreeCAD shows the exact time in the operations after creation (cycle time).</source>
        <translation>Für die Schätzung zuerst eine SVG-Datei laden. Die genaue Zeit zeigt FreeCAD nach dem Erstellen in den Operationen (Zykluszeit).</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1525"/>
        <source>Estimated from area, stepover, step down and feed rate. FreeCAD shows the exact time in the operations after creation (cycle time).</source>
        <translation>Aus Fläche, Bahnabstand, Zustellung und Vorschub geschätzt. Die genaue Zeit zeigt FreeCAD nach dem Erstellen in den Operationen (Zykluszeit).</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1535"/>
        <source>Name of the inlay</source>
        <translation>Name des Inlays</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1539"/>
        <source>Post processor of the jobs</source>
        <translation>Postprozessor der Jobs</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1546"/>
        <source>(none - use the post processor above)</source>
        <translation>(keine – Postprozessor oben verwenden)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1547"/>
        <source>Machine from the CAM machine settings. It supplies the post processor and the rapid speeds and axis limits for feeds and cycle time.</source>
        <translation>Maschine aus den CAM-Maschineneinstellungen. Sie liefert den Postprozessor sowie Eilgang und Achsgrenzen für Vorschübe und Bearbeitungszeit.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1549"/>
        <source>Machine</source>
        <translation>Maschine</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1550"/>
        <source>Create job for the pocket (base board)</source>
        <translation>Job für die Tasche (Grundholz) anlegen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1551"/>
        <source>Create job for the plug</source>
        <translation>Job für den Stempel anlegen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1552"/>
        <source>Check toolpaths after computing</source>
        <translation>Fräswege nach dem Berechnen prüfen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1555"/>
        <source>Also write G-code right away (one file per operation)</source>
        <translation>G-Code zusätzlich gleich schreiben (eine Datei pro Operation)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1559"/>
        <source>Folder of the SVG file</source>
        <translation>Ordner der SVG-Datei</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1567"/>
        <location filename="../VInlayGui.py" line="1651"/>
        <source>Output folder</source>
        <translation>Ausgabeordner</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1569"/>
        <source>Name of the job</source>
        <translation>Name des Jobs</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1570"/>
        <source>File name prefix</source>
        <translation>Dateiname-Präfix</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1572"/>
        <source>Board center (= center of the logo)</source>
        <translation>Brettmitte (= Mitte des Logos)</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1573"/>
        <source>Front left corner</source>
        <translation>Ecke vorne links</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1574"/>
        <source>This is where you set X0/Y0 on the machine. Z0 is always the top surface of the board. Applies to both boards, marked with a cross in the sketch below.</source>
        <translation>Hier setzt du an der Fräse X0/Y0. Z0 ist immer die Oberfläche des Bretts. Gilt für beide Bretter, in der Skizze unten als Kreuz eingezeichnet.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1578"/>
        <source>Z0 = top surface of the board</source>
        <translation>Z0 = Oberfläche des Bretts</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1579"/>
        <source>Origin X/Y</source>
        <translation>Nullpunkt X/Y</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1580"/>
        <source>&lt;b&gt;Stock&lt;/b&gt; (cut size of the boards, for model, stock and simulation):</source>
        <translation>&lt;b&gt;Rohteil&lt;/b&gt; (Zuschnitt der Bretter, für Modell, Rohteil und Simulation):</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1582"/>
        <source>Wood around the logo on the base board.</source>
        <translation>Holz rund um das Logo beim Grundholz.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1583"/>
        <source>Around the logo the plug board is milled down to plug height. In the middle of this zone you saw off the clamping margin before gluing. It must be wider than the saw blade plus some clearance.</source>
        <translation>Rund um das Logo wird das Stempelbrett auf Stempelhöhe abgefräst. In der Mitte dieser Zone sägst du den Spannrand ab, bevor du verleimst. Sie muss breiter sein als das Sägeblatt plus etwas Luft.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1584"/>
        <source>Outer margin that stays for clamping on the machine. It is sawn off before gluing.</source>
        <translation>Aussen stehen bleibender Rand zum Festspannen auf der Fräse. Wird vor dem Verleimen abgesägt.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1644"/>
        <source>Choose SVG</source>
        <translation>SVG wählen</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1664"/>
        <source>Original size {w:.1f} x {h:.1f} mm</source>
        <translation>Originalgrösse {w:.1f} x {h:.1f} mm</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1667"/>
        <source>SVG not readable: {e}</source>
        <translation>SVG nicht lesbar: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1798"/>
        <location filename="../VInlayGui.py" line="1824"/>
        <source>Error: {e}</source>
        <translation>Fehler: {e}</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1829"/>
        <source>Logo {w:.1f} x {h:.1f} mm, computed in {s:.0f} s

</source>
        <translation>Logo {w:.1f} x {h:.1f} mm, berechnet in {s:.0f} s

</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1831"/>
        <source>

Notes:
</source>
        <translation>

Hinweise:
</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1833"/>
        <source>

You find the jobs in the tree under the inlay object. Origin, stock, tools and feed rates can be set there as usual - they are kept when updating. Create G-code as usual with Post Process.</source>
        <translation>

Die Jobs findest du im Baum unter dem Inlay-Objekt. Nullpunkt, Rohteil, Werkzeuge und Vorschübe kannst du dort wie gewohnt einstellen – sie bleiben beim Aktualisieren erhalten. G-Code wie gewohnt über Post Process erzeugen.</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1872"/>
        <source>Edit V-Inlay ...</source>
        <translation>V-Inlay bearbeiten ...</translation>
    </message>
</context>
<context>
    <name>VInlay_Create</name>
    <message>
        <location filename="../VInlayGui.py" line="1907"/>
        <source>V-Inlay ...</source>
        <translation>V-Inlay ...</translation>
    </message>
    <message>
        <location filename="../VInlayGui.py" line="1908"/>
        <source>V-carve inlay: creates an inlay object with one CAM job each for pocket and plug</source>
        <translation>V-Carve-Inlay: legt ein Inlay-Objekt mit je einem CAM-Job für Tasche und Stempel an</translation>
    </message>
</context>
</TS>
