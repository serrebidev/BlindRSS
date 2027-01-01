# Przewodnik użytkownika BlindRSS

## Przewodnik użytkownika BlindRSS {#user-guide}

BlindRSS to klient RSS i podcastów na komputer, dostosowany do pracy z czytnikiem
ekranu. Obsługuje kanały RSS i Atom, odtwarza dołączone do nich podcasty i filmy oraz
działa samodzielnie lub z kontem hostowanym, takim jak Miniflux, Inoreader, The Old
Reader albo BazQux.

Ten przewodnik jest zapisany w aplikacji, dlatego działa bez połączenia z internetem i
bez przeglądarki internetowej. Aby go otworzyć, naciśnij F1 w dowolnym miejscu BlindRSS.
Jeżeli używana kontrolka, okno dialogowe, element menu lub okno ma własną sekcję, F1
otworzy przewodnik w tej sekcji.

Wszystko opisane tutaj jest dostępne z klawiatury. Korzystaj ze spisu treści, by
przechodzić między sekcjami, albo z pola wyszukiwania, jeśli chcesz znaleźć słowo w
dowolnym miejscu przewodnika.

## Pierwsze kroki {#getting-started}

Przy pierwszym uruchomieniu BlindRSS nie ma żadnych kanałów. Możesz je dodać na kilka
sposobów:

- Naciśnij Ctrl+N, aby dodać kanał, którego adres znasz. Zobacz Dodawanie kanału.
- Naciśnij Ctrl+Shift+F, aby przeszukać katalogi podcastów i kanałów według nazwy.
  Zobacz Wyszukiwanie podcastów i kanałów RSS.
- Zaimportuj plik OPML wyeksportowany z innego czytnika. Zobacz Importowanie OPML.
- Zaimportuj archiwum YouTube Takeout, aby zasubskrybować wszystkie kanały, które
  już obserwujesz. Zobacz Importowanie archiwum YouTube Takeout.
- Zaloguj się do konta hostowanego w Narzędzia, Ustawienia, Dostawca, a BlindRSS wczyta
  subskrypcje, które już są na tym koncie. Zobacz Konta online i dostawcy.

Gdy masz już kanały, naciśnij F5, aby je odświeżyć. Nowe artykuły pojawią się na liście
artykułów, a przy kanałach w drzewie liczba nieprzeczytanych.

Na początku warto zajrzeć w trzy miejsca: Narzędzia, Ustawienia (sposób działania
BlindRSS), Narzędzia, Skróty klawiszowe (każde polecenie i jego klawisz) oraz ten
przewodnik.

## Okno główne {#main-window}

Okno główne ma cztery obszary oraz pasek menu i pasek stanu. Tab i Shift+Tab przechodzą
między nimi.

- Drzewo kanałów i folderów po lewej stronie.
- Pole wyszukiwania nad listą artykułów.
- Lista artykułów.
- Panel czytania pod listą artykułów.

Pasek menu zawiera pozycje Plik, Kanały, Edycja, Widok, Odtwarzacz, Narzędzia i Pomoc.
Naciśnij Alt, żeby do niego przejść, a potem używaj klawiszy strzałek. Każdy element
menu ma klawisz dostępu w każdym języku interfejsu, a za ostatnim menu strzałka wraca do
pierwszego i odwrotnie.

Opcja „Zapamiętuj ostatnio wybrany kanał/folder przy starcie” w Ustawienia, Ogólne
określa, czy BlindRSS otworzy ponownie ostatnio czytany kanał.

## Lista kanałów i folderów {#feed-tree}

Drzewo po lewej stronie zawiera kanały i ich kategorie, wirtualne foldery oraz wbudowane
widoki (Wszystkie artykuły, Ulubione i Usunięte artykuły).

- Strzałki w górę i w dół przechodzą między elementami.
- Strzałka w prawo rozwija kategorię, strzałka w lewo ją zwija.
- Przejście na element wczytuje jego artykuły na listę.
- F2 otwiera właściwości wybranego kanału lub kategorii.
- Klawisz kontekstowy albo Shift+F10 otwiera menu kontekstowe.

Przy kanale z nieprzeczytanymi artykułami jest podana ich liczba. W Ustawienia, Ogólne
wybierzesz, czy po uruchomieniu kategorie są rozwinięte, czy zwinięte.

Kanały, których nie udało się zaktualizować, pokazuje polecenie Kanały, Wyświetl błędy
kanałów.

## Lista artykułów {#article-list}

Lista artykułów pokazuje artykuły elementu wybranego w drzewie i uwzględnia bieżący
filtr artykułów, kolejność sortowania oraz wpisane wyszukiwanie.

- Strzałki w górę i w dół przechodzą między artykułami.
- Enter otwiera albo odtwarza wybrany artykuł.
- Shift+Strzałka w górę i Shift+Strzałka w dół rozszerzają zaznaczenie. Można więc
  wykonać działanie na kilku artykułach jednocześnie.
- Backspace oznacza wybrany artykuł jako przeczytany albo z powrotem jako
  nieprzeczytany.
- Delete usuwa wybrane artykuły; Shift+Delete usuwa je bez pytania o potwierdzenie.
- Ctrl+D dodaje artykuł do ulubionych lub go z nich usuwa.
- Klawisz kontekstowy albo Shift+F10 otwiera menu kontekstowe.

Wyświetlane kolumny i ich kolejność możesz ustawić globalnie i osobno dla każdego
kanału. Zobacz Kolumny listy artykułów.

## Panel czytania {#reading-pane}

Panel czytania pod listą artykułów zawiera tekst wybranego artykułu. Jest to pole
tekstowe tylko do odczytu, więc czytnik ekranu może je czytać wiersz po wierszu, słowo
po słowie lub znak po znaku, a tekst można zaznaczać i kopiować.

- Ctrl+F wyszukuje w tekście artykułu.
- F3 i Shift+F3 przechodzą do następnego i poprzedniego dopasowania.
- Enter na linku otwiera go, jeśli w Ustawienia, Kanały i artykuły włączysz pokazywanie
  linków.

W Ustawienia, Kanały i artykuły możesz wybrać, jak BlindRSS przedstawia tekst: czy
odczytuje nagłówki, oznacza elementy list punktorami i numerami, oznacza cytaty,
pokazuje adresy linków i opisuje tabele. Tekst alternatywny obrazów włączysz w
Ustawienia, Ogólne, a dla jednego kanału w jego menu kontekstowym.

Jeżeli kanał publikuje tylko krótkie podsumowanie, BlindRSS może pobrać pełny tekst
artykułu. Zobacz Odzyskiwanie pełnego tekstu artykułów.

## Okno artykułu {#article-window}

Plik, Otwórz artykuł otwiera stronę w osobnym oknie. Zostaje ono otwarte przez cały
czas, gdy przechodzisz dalej po liście.

Okno zawiera pole tekstowe tylko do odczytu. Czytanie i zaznaczanie działają w nim tak
samo jak w panelu czytania. Escape zamyka okno.

## Pole wyszukiwania {#search-field}

Pole wyszukiwania nad listą artykułów filtruje bieżący widok. Zatwierdzasz klawiszem
Enter.

- Ctrl+E przenosi fokus do pola wyszukiwania.
- Enter potwierdza wpisane wyszukiwanie.
- Aby przywrócić pełną listę, skasuj tekst i naciśnij Enter.

Jeśli nie korzystasz z pola wyszukiwania, możesz je ukryć. Służy do tego polecenie Pokaż
pole wyszukiwania w menu Widok. Opcja „Dopasowania wyszukiwania” w Ustawienia, Ogólne
określa, czy wyszukiwanie obejmuje tylko tytuły, czy także tekst artykułów.

Wyszukiwanie, które chcesz zachować, możesz zapisać na stałe. Zobacz Trwałe
wyszukiwania.

## Pasek stanu {#status-bar}

Pasek stanu na dole głównego okna ma cztery pola:

- Krótkotrwałe komunikaty, na przykład liczba artykułów, które pasują do filtra.
- Działania w tle, na przykład trwające odświeżanie kanału lub pobieranie.
- Stan odtwarzania: co jest odtwarzane, ile czasu minęło i ile zostało.
- Miejsce w tekście, gdy jesteś w panelu czytania, na przykład „Wiersz 3 z 64”.

## Menu kontekstowe {#context-menus}

Drzewo kanałów i lista artykułów mają własne menu kontekstowe, otwierane klawiszem
kontekstowym albo Shift+F10. Zawierają polecenia dla wybranego elementu: odświeżanie,
oznaczanie jako przeczytane, edytowanie, usuwanie, kopiowanie linków, dodawanie
multimediów do kolejki itd.

F1 działa także w menu kontekstowym: otwiera sekcję tego przewodnika, która objaśnia
bieżący element.

## Dodawanie kanału {#adding-feeds}

Menu Kanały, Dodaj kanał (Ctrl+N) subskrybuje kanał o podanym adresie.

Wklej lub wpisz adres kanału albo samej witryny; gdy adres nie jest kanałem, BlindRSS
szuka go sam na stronie. Możesz również wkleić adres kanału lub playlisty YouTube,
profil Mastodon lub Bluesky, społeczność PieFed lub Lemmy, stronę SoundCloud lub
Mixcloud albo adres Reddit czy Groups.io, a BlindRSS przekształci go w kanał.

Wybierz kategorię, do której kanał ma trafić, albo Bez kategorii.

Jeśli nie znasz adresu, zobacz Wyszukiwanie podcastów i kanałów RSS.

## Wykrywanie kanałów na stronie {#detect-feeds}

Polecenie w menu Kanały, Wykryj kanały na stronie zapyta cię o adres zwykłej strony
internetowej i wyświetli kanały, które ta strona udostępnia. Możesz je subskrybować, nie
szukając linku do kanału.

To przydatne polecenie szczególnie wtedy, gdy witryna ma link „subskrybuj” lub „RSS”, do
którego trudno dotrzeć, albo gdy strona oferuje kilka kanałów (wszystkie wpisy, jedna
kategoria, komentarze) i chcesz wybrać jeden z nich.

## Wyszukiwanie podcastów i kanałów RSS {#find-podcast}

Narzędzia, Znajdź podcast lub kanał RSS (Ctrl+Shift+F) przeszukuje katalogi podcastów i
kanałów według nazwy, tematu lub adresu witryny, więc możesz subskrybować kanał, nie
znając jego adresu.

1. Wpisz w polu wyszukiwania to, czego szukasz: nazwę podcastu, temat albo adres
   witryny.
2. Wybierz źródło albo pozostaw „Wszystkie źródła”.
3. Naciśnij Enter lub przycisk Szukaj.
4. Przechodź strzałkami po liście wyników. Każdy wiersz pokazuje tytuł, katalog, z
   którego pochodzi, oraz szczegóły.
5. Naciśnij Enter na wyniku albo wybierz OK, aby go subskrybować.

Wyszukiwania są wykonywane w kilku katalogach jednocześnie. Wyniki pojawiają się, gdy
odpowiedzą wszystkie, najpóźniej po minucie. Escape zamyka okno dialogowe.

## Katalogi podcastów i kanałów {#podcast-directories}

W polu Źródło w oknie Znajdź podcast lub kanał RSS wybierasz, gdzie szukać. Oprócz
„Wszystkie źródła”, „Wszystkie źródła podcastów” i „Wszystkie źródła kanałów RSS”
poniższe katalogi są dostępne osobno:

- Katalogi podcastów: iTunes (Apple Podcasts), gPodder, fyyd, Podverse, SoundCloud i
  Mixcloud.
- Katalogi kanałów: NewsBlur, Feedspot, Google News, Bing News i Feedly.
- Wyszukiwanie witryn i społeczności: YouTube, Reddit, Groups.io i Fediwersum (Mastodon,
  Bluesky, PieFed oraz Lemmy lub Kbin, które można też wybierać osobno).
- Wykrywanie na podstawie adresu: Feedsearch oraz skanowanie witryny, w którym BlindRSS
  sam pobiera witrynę i szuka w niej kanałów.

BlindRSS nie polega na jednym katalogu. Opcja „Wszystkie źródła” przeszukuje naraz
katalogi podcastów i kanałów RSS i łączy wyniki ze wszystkich. Ogólne kanały zapytań
Google News umieszcza poniżej bezpośrednich dopasowań. Feedly trzeba wybrać osobno.

## Subskrybowanie wyniku wyszukiwania {#subscribing}

Aby subskrybować wynik w oknie Znajdź podcast lub kanał RSS, naciśnij na nim Enter albo
zaznacz go i wybierz OK. W Wyszukiwaniu filmów użyj polecenia Subskrybuj z menu
kontekstowego.

Podcasty z katalogów, kanały YouTube i konta w Fediwersum subskrybujesz tak samo. Nowy
kanał pojawia się w drzewie i od razu się odświeża.

BlindRSS zapyta o kategorię. Anuluj nie przerywa dodawania: kanał trafi wtedy do Bez
kategorii.

## Archiwum podcastów {#podcast-archive}

W Narzędzia, Archiwum podcastów przejrzysz pełną historię odcinków podcastu: te, które
nadal są w jego kanale, i starsze, które odzyskał BlindRSS. Możesz je też pobierać
partiami.

Wiele kanałów podcastów publikuje tylko najnowsze odcinki. Odzyskiwanie archiwum działa
automatycznie w tle; w tym oknie widzisz jego stan, możesz ręcznie uruchomić je jeszcze
raz i pobrać to, co znalazło.

- Wybierz podcast w polu Podcast.
- Filtruj odcinki zawęża listę podczas pisania.
- Skanuj archiwum ponownie powtarza odzyskiwanie dla tego podcastu.
- Znajdź lub dodaj podcast otwiera wyszukiwanie kanałów. Przydaje się, gdy chcesz
  zarchiwizować podcast, którego jeszcze nie subskrybujesz.
- Odtwórz odtwarza wybrany odcinek, Pobierz zaznaczone go pobiera, a Pobierz wszystkie
  pobiera wszystkie odcinki podcastu, także ukryte przez filtr.
- Anuluj pobieranie zatrzymuje pobieranie po bieżącym odcinku.

Okno pozostaje otwarte podczas pobierania partii, więc możesz dalej czytać.

## Wyszukiwanie filmów {#video-search}

Narzędzia, Wyszukiwanie filmów przeszukuje za jednym razem wszystkie witryny, w których
może szukać yt-dlp. Enter odtwarza wynik, a Subskrybuj w menu kontekstowym dodaje jego
kanał.

- Wpisz wyszukiwany tytuł i naciśnij Enter albo przycisk Szukaj.
- Pole Witryny wyszukiwania ogranicza wyszukiwanie do jednej witryny; domyślnie
  przeszukiwane są wszystkie.
- Wyniki pojawiają się w miarę odpowiedzi witryn, najpierw z tych popularnych. Niektóre
  tytuły uzupełniają się dopiero po chwili.
- Wczytaj więcej wyników pobiera kolejną partię z każdej witryny.
- Sortowanie według nagłówka kolumny zmienia kolejność otrzymanych wyników.

Ten sam film znaleziony w kilku witrynach zajmuje jeden wiersz. Witryny dla dorosłych są
wykluczone. Aby w nich szukać, włącz w Ustawienia, Zaawansowane opcję „Włącz strony dla
dorosłych w wyszukiwaniu wideo”, a potem wybierz je w polu Witryny wyszukiwania.

## Otwieranie artykułu z adresu URL {#open-article-url}

Plik, Otwórz artykuł. Program poprosi o adres dowolnej strony internetowej i otworzy jej
tekst w osobnym oknie BlindRSS. Zobacz Okno artykułu.

To polecenie przydaje się, gdy ktoś przysłał ci pojedynczą stronę i nie chcesz niczego
subskrybować. Jeżeli strona jest wątkiem forum lub dyskusji, BlindRSS wczyta cały wątek.
Zobacz Fora i wątki dyskusyjne.

## Otwieranie adresu URL multimediów {#open-media-url}

Plik, Otwórz adres URL multimediów odtwarza albo pobiera dźwięk lub wideo z podanego
adresu.

Możesz podać bezpośredni link do multimediów albo adres strony z serwisu obsługiwanego
przez yt-dlp, na przykład YouTube, Rumble, Odysee albo SoundCloud. W polu Akcja
wybierasz, czy nagranie odtworzyć, czy pobrać.

## Usuwanie kanału {#removing-feeds}

Menu Kanały, Usuń kanał anuluje subskrypcję wybranego kanału. To samo polecenie znajduje
się w menu kontekstowym kanału.

Razem z kanałem znikają jego artykuły. Pliki pobrane wcześniej na dysk zostają. Jeżeli
używasz dostawcy hostowanego, BlindRSS anuluje subskrypcję także na koncie u tego
dostawcy.

Aby usunąć całą kategorię wraz ze wszystkim, co zawiera, użyj Usuń kategorię i
kanały z menu kontekstowego kategorii. Zobacz Kategorie i podkategorie.

## Właściwości kanału {#feed-properties}

F2 albo Edytuj kanał w menu kontekstowym otwiera właściwości wybranego kanału.

- Tytuł, który możesz zmienić; „Przywróć domyślny tytuł kanału” w menu kontekstowym
  przywraca tytuł nadany przez sam kanał.
- Adres i kategoria, do której kanał należy.
- Interwał odświeżania tego kanału.
- Co się dzieje po usunięciu artykułu z tego kanału.
- Własny układ kolumn listy artykułów na karcie Nagłówki list, zastępujący układ
  globalny.

Wyświetl opis kanału w menu kontekstowym listy artykułów pokazuje opis wybranego
artykułu.

## Kategorie i podkategorie {#categories}

Kategorie grupują kanały w drzewie i mogą być zagnieżdżone: kategoria może zawierać
kanały i kolejne podkategorie.

- Plik, Dodaj kategorię tworzy kategorię.
- Dodaj podkategorię w menu kontekstowym kategorii tworzy ją wewnątrz tej kategorii.
- Edytuj kategorię zmienia jej nazwę lub ją przenosi. Zobacz Właściwości kategorii.
- Usuń kategorię usuwa kategorię, lecz zachowuje jej kanały.
- Usuń kategorię i kanały usuwa kategorię i anuluje subskrypcję wszystkiego, co się w
  niej znajduje.
- Importuj tutaj OPML importuje plik bezpośrednio do tej kategorii.
- Eksportuj kategorię do OPML eksportuje tylko tę gałąź.

Niektórzy dostawcy hostowani przechowują kategorie na jednej płaskiej liście, bez
podkategorii. BlindRSS informuje wtedy o tym, a opcje przenoszenia do kategorii
nadrzędnej są niedostępne.

## Właściwości kategorii {#category-properties}

Edytuj kategorię otwiera właściwości kategorii: jej nazwę i kategorię nadrzędną,
w której się znajduje.

Gdy przenosisz kategorię, przenoszą się wraz z nią także jej podkategorie i kanały.

## Odświeżanie kanałów {#refreshing}

- F5 odświeża wszystkie kanały.
- Ctrl+F5 odświeża tylko wybrany kanał.
- Shift+F5 zatrzymuje trwające odświeżanie.
- Odśwież kategorię w menu kontekstowym kategorii odświeża tę gałąź.

Postęp pojawia się w drugim polu paska stanu.

Automatyczne odświeżanie konfigurujesz w Ustawienia, Kanały i artykuły. Możesz tam podać
interwał, liczbę kanałów odświeżanych w jednym momencie, liczbę połączeń na host, limit
czasu dla kanału i liczbę ponownych prób po nieudanym odświeżeniu kanału. Opcja
„Automatycznie odświeżaj kanały po uruchomieniu” odświeża wszystko przy starcie, a
„Automatyczne odświeżanie kanałów dodanych w programie” pozwala wybrać, czy BlindRSS ma
użyć pamięci podręcznej, czy wymusić pełne odświeżenie.

## Kanały z błędami {#feed-errors}

Menu Kanały, Wyświetl błędy kanałów otwiera okno Kanały z błędami. Są w nim kanały,
których ostatnio nie udało się zaktualizować, i przyczyny.

Kanał, który przestał działać, wygląda w drzewie jak kanał bez nowych artykułów, więc
warto zaglądać do tego okna. Masz do dyspozycji:

- Odśwież zaznaczone, aby od razu spróbować ponownie.
- Kopiuj szczegóły, aby umieścić tekst błędu w schowku.
- Właściwości kanału, aby poprawić adres.
- Usuń kanał, gdy kanał zniknął na dobre.

Typowe przyczyny to przeniesiony lub wycofany kanał, witryna wymagająca teraz
weryfikacji przeglądarki (zobacz Importowanie plików cookie witryn) oraz tymczasowa
awaria serwera.

## Dziennik RSS {#rss-log}

Narzędzia, Dziennik RSS pokazuje historię importów i aktualizacji: co każdy
import OPML dodał, co pominął, bo już było, a czego nie udało się dodać, oraz
nieudane aktualizacje kanałów dodanych w programie, od najnowszych. Kanały
z błędami pokazują tylko stan bieżący; dziennik RSS zapisuje, co się działo.

Możesz filtrować wpisy według kategorii, przeczytać szczegóły wpisu, skopiować jeden
wpis lub całą listę, wyeksportować dziennik do pliku tekstowego albo go wyczyścić.
Dziennik przechowuje najwyżej 500 wpisów przez 30 dni.

Po imporcie OPML komunikat końcowy („zaimportowane: X, nieudane: Y”) odsyła tutaj po
szczegóły dla poszczególnych kanałów. Przy zbiorczym imporcie do Miniflux dziennik
podaje tylko, czy serwer przyjął plik.

## Importowanie OPML {#import-opml}

OPML to standardowy format pliku z listą subskrypcji kanałów. Każdy czytnik kanałów
potrafi taki plik wyeksportować, więc dzięki OPML przeniesiesz subskrypcje z innego
czytnika do BlindRSS bez dodawania ich pojedynczo.

Menu Kanały, Importuj OPML umożliwia dodanie wszystkich kanałów z pliku OPML, zachowując
opisaną w nim strukturę kategorii. Kanały, które już subskrybujesz, nie są dublowane.

Importuj tutaj OPML w menu kontekstowym kategorii umieszcza cały import w tej kategorii
zamiast na najwyższym poziomie.

Aby uzyskać plik OPML z innego czytnika, poszukaj w jego ustawieniach opcji
„Eksportuj”, „Kopia zapasowa” albo „Subskrypcje”.

## Eksportowanie OPML {#export-opml}

Menu Kanały, Eksportuj OPML zapisuje wszystkie twoje subskrypcje wraz z kategoriami do
pliku OPML.

Możesz w ten sposób zrobić kopię zapasową subskrypcji, przenieść je do innego czytnika
lub na inny komputer albo udostępnić komuś zestaw kanałów. Eksportuj kategorię do OPML w
menu kontekstowym kategorii eksportuje tylko tę gałąź.

OPML zawiera tylko subskrypcje. Plik, Utwórz kopię zapasową danych zapisuje też
całą resztę: ustawienia, subskrypcje, stan przeczytania i ulubione, reguły
filtrowania, wirtualne foldery, pozycje odtwarzania i zapisane pliki cookie
witryn, wszystko w jednym pliku ZIP. Kopia zawiera hasła, klucze API i pliki
cookie, więc nie udostępniaj jej nikomu.

Plik, Przywróć dane zastępuje dane programu danymi z kopii zapasowej. BlindRSS najpierw
pyta o zgodę, a potem uruchamia się ponownie.

W Ustawienia, Ogólne możesz też włączyć automatyczną kopię zapasową raz
dziennie. BlindRSS zachowuje siedem ostatnich kopii automatycznych w folderze
Backups obok danych, chyba że wybierzesz inny folder.

## Importowanie archiwum YouTube Takeout {#import-youtube-takeout}

Google Takeout to usługa eksportu danych Google. Archiwum YouTube Takeout to plik ZIP
zawierający dane YouTube, w tym listę subskrybowanych kanałów. Menu Kanały, Importuj
YouTube Takeout odczytuje ten ZIP i subskrybuje te kanały jako kanały RSS, dzięki czemu
nowe filmy z każdego kanału pojawiają się jako artykuły.

Aby uzyskać archiwum:

1. Przejdź do takeout.google.com i zaloguj się na konto Google, na którym masz
   subskrypcje YouTube.
2. Wybierz „Odznacz wszystko”, a następnie zaznacz tylko YouTube i YouTube Music.
3. W „Uwzględniono wszystkie dane YouTube” pozostaw co najmniej „subskrypcje”;
   „historia” i „playlisty” są opcjonalne, ale BlindRSS też może z nich skorzystać.
4. Wybierz jednorazowy eksport do pliku ZIP i poczekaj na wiadomość e-mail od Google;
   przygotowanie dużego archiwum może zająć wiele godzin.
5. Pobierz ZIP, wybierz Kanały, Importuj YouTube Takeout i wskaż pobrany plik.

BlindRSS pokazuje następnie znalezione dane pogrupowane według źródła i pozwala
wybrać grupy do zaimportowania:

- Subskrypcje: obserwowane kanały.
- Historia: kanały z historii oglądania.
- Twoje własne kanały.
- Playlisty, każda jako osobny kanał.

Gdy później zaimportujesz drugie archiwum, BlindRSS doda tylko to, co nowe.

Zamiast archiwum Takeout możesz użyć Narzędzia, Konto YouTube: BlindRSS zaloguje się do
twojego konta YouTube i będzie je regularnie sprawdzać. Wybierz Zaloguj się. W polu
stanu pojawi się krótki kod. Otwórz w przeglądarce google.com/device (robi to przycisk
Otwórz stronę logowania, a Kopiuj kod umieszcza kod w schowku), wpisz kod i zatwierdź. W
BlindRSS nie wpisujesz hasła.

Po zatwierdzeniu BlindRSS pyta, do której kategorii mają trafić kanały. Wybierz ją z
listy albo użyj przycisku Nowa kategoria. BlindRSS doda do tej kategorii wszystkie
kanały, które subskrybujesz w YouTube. Pojawi się w niej też jeden kanał Polecane z
filmami ze strony głównej twojego konta YouTube. Potem, gdy program działa, BlindRSS
aktualizuje konto co 15 minut: dodaje nowe subskrypcje i odświeża Polecane. Aktualizuj
konto teraz sprawdza konto od razu, a Zmień kategorię pozwala wybrać inną kategorię dla
nowych kanałów i kanału Polecane. Pole wyboru automatycznej aktualizacji włącza i
wyłącza zarówno dodawanie subskrypcji, jak i odświeżanie Polecanych.

Polecane są tylko na tym komputerze, także gdy używasz konta hostowanego. Film dodany do
ulubionych zostaje, nawet gdy YouTube przestanie go polecać. Po wylogowaniu znikają
Polecane, także filmy z nich dodane do ulubionych.

Anulowanie subskrypcji w YouTube nie usuwa kanału z BlindRSS. Wyloguj się usuwa dane
logowania, a dodane kanały zostawia. Aby cofnąć dostęp po stronie Google, usuń „YouTube
TV” w sekcji „Twoje połączenia z aplikacjami i usługami innych firm” na
myaccount.google.com.

## Trwałe wyszukiwania {#persistent-search}

Trwałe wyszukiwanie to zapisana fraza, którą BlindRSS podpowiada w polu wyszukiwania i w
menu tego pola.

Plik, Konfiguruj trwałe wyszukiwanie zarządza listą: Dodaj tworzy wyszukiwanie z
wpisanej frazy, a Usuń je kasuje.

Trwałe wyszukiwanie przydaje się, gdy śledzisz jakiś temat we wszystkich kanałach:
nazwisko, produkt albo miejsce. Gdy sama fraza nie wystarcza, użyj wirtualnych folderów.

## Wirtualne foldery {#smart-folders}

Wirtualny folder to folder w drzewie, którego zawartość określa reguła, a nie kanał, z
którego pochodzi artykuł.

Nowy wirtualny folder w menu kontekstowym pozycji Wirtualne foldery otwiera edytor
reguł. Reguła to zestaw warunków połączonych opcją „Wszystkie warunki (ORAZ)” albo
„Dowolny warunek (LUB)”.

Warunki sprawdzają te pola:

- Pola tak/nie: przeczytany, ulubiony, otwarty, zaktualizowany.
- Pola tekstowe: tytuł, treść, opis, autor, kanał, adres URL i tag, czyli kategorie lub
  tagi publikowane przez samą witrynę.

W warunkach tekstowych wybierasz operator: zawiera, nie zawiera, jest równe albo zaczyna
się od.

Wirtualne foldery tylko pokazują artykuły, które już masz. Aby zmieniać artykuły, gdy
tylko nadejdą, użyj reguł filtrowania.

## Reguły filtrowania {#filter-rules}

Narzędzia, Reguły filtrowania służą do porządkowania artykułów. Reguły działają na
przychodzące artykuły tak jak filtry poczty na przychodzące wiadomości.

Każda reguła to warunek, który ustawiasz w tym samym edytorze reguł co w wirtualnych
folderach, i zestaw akcji:

- Przenieś artykuł do kategorii.
- Oznacz go etykietą z kategorią i zostaw w dotychczasowym miejscu.
- Oznacz go jako przeczytany.
- Oznacz go jako ulubiony.
- Usuń go w sposób wybrany w ustawieniach.
- Pomiń powiadomienie o nowym artykule.

Reguły działają w kolejności z listy. Każda włączona reguła, która pasuje do artykułu,
wykonuje swoje akcje. Jeśli reguła ma włączoną opcję „Zatrzymaj przetwarzanie kolejnych
reguł, gdy ta reguła pasuje”, dalsze reguły już nie działają na ten artykuł. Przesuwaj
reguły w górę i w dół, aby określić, która ma pierwszeństwo.

Reguła musi mieć co najmniej jedną akcję.

## Filtr artykułów {#article-filter}

Widok, Filtr artykułów zawęża każdy widok według tego, czy artykuł jest przeczytany i
czy ma załączone multimedia. Filtry z obu grup działają jednocześnie.

- Ctrl+1: wszystkie artykuły.
- Ctrl+2: tylko nieprzeczytane.
- Ctrl+3: tylko przeczytane.
- Ctrl+4: multimedia i bez multimediów.
- Ctrl+5: tylko z multimediami.
- Ctrl+6: tylko bez multimediów.

Filtr działa na każdy element wybrany w drzewie. W wirtualnych folderach i Usuniętych
artykułach działa tylko filtr multimediów. „Tylko z multimediami” to najszybszy sposób
na zamianę mieszanego kanału w listę podcastów.

## Sortowanie artykułów {#sorting}

Widok, Sortuj według porządkuje listę artykułów według daty, nazwy, autora, opisu,
kanału lub stanu. Rosnąco przełącza kierunek; domyślnie najnowsze są pierwsze.

Sortowanie działa w każdym widoku, a BlindRSS pamięta je po ponownym uruchomieniu.
Sortowanie według kanału jest przydatne w widoku Wszystkie artykuły i w wirtualnych
folderach, gdzie artykuły pochodzą z wielu źródeł.

## Kolumny listy artykułów {#list-headers}

Kolumny na liście artykułów i ich kolejność możesz wybrać samodzielnie. Tytuł jest
zawsze pierwszy. Ustawienia, Nagłówki list ustawia układ globalny; karta Nagłówki list
we właściwościach kanału pozwala wybrać inny układ dla tego kanału, a „Użyj globalnego
układu kolumn” przywraca układ globalny.

Im mniej kolumn, tym mniej czytnik ekranu odczytuje w każdym wierszu, więc warto usunąć
te, których nie używasz.

## Otwieranie artykułów {#opening-articles}

Enter na liście odtwarza wybrany artykuł, jeśli zawiera dźwięk lub film. Każdy inny
otwiera w przeglądarce internetowej. Aby przeczytać artykuł w BlindRSS, przejdź
klawiszem Tab do panelu czytania.

- Otwórz artykuł w menu kontekstowym robi to samo.
- Otwórz w domyślnej przeglądarce otwiera adres artykułu w systemowej przeglądarce
  internetowej.

Otwarcie artykułu albo przejście do panelu czytania oznacza go jako przeczytany.

## Przeczytane i nieprzeczytane artykuły {#read-status}

- Backspace albo Przełącz przeczytane/nieprzeczytane zmienia stan wybranego artykułu.
- Ctrl+Shift+R oznacza jako przeczytane wszystkie elementy we wszystkich kanałach, po
  potwierdzeniu.
- Oznacz wszystkie elementy jako przeczytane w menu kontekstowym kanału lub kategorii
  robi to samo dla tej gałęzi.
- Oznacz jako przeczytane i Oznacz jako nieprzeczytane w menu kontekstowym listy
  artykułów działają na całym zaznaczeniu i mówią, ilu artykułów dotyczą.

Filtr artykułów może ukryć przeczytane artykuły.

## Ulubione {#favorites}

Ctrl+D dodaje wybrany artykuł do Ulubionych albo usuwa go z nich, jeśli już tam jest.
Widok Ulubione w drzewie zawiera wszystkie oznaczone artykuły.

Zasady przechowywania nie dotyczą ulubionych: gdy BlindRSS usuwa starsze artykuły,
ulubione zostawia. To, czy artykuł jest ulubiony, może też być warunkiem w wirtualnych
folderach i regułach filtrowania.

## Usunięte artykuły {#deleted-articles}

Działanie klawisza Delete ustawiasz w Ustawienia, Ogólne, w opcji „Gdy usuwam artykuł”:

- „Przenieś do Usuniętych artykułów (można przywrócić)”.
- „Usuń go na stałe”.
- „Przenieś go do kategorii”, którą wskażesz.

Przy pierwszym ustawieniu usunięte artykuły trafiają do widoku Usunięte artykuły w
drzewie. Przywróć artykuł umieszcza go z powrotem na liście, a usunięcie z tego widoku
kasuje go na dobre.

„Potwierdzaj przed usunięciem artykułów” decyduje, czy BlindRSS pyta o potwierdzenie.
Shift+Delete zawsze usuwa bez pytania.

## Odzyskiwanie pełnego tekstu artykułów {#full-text}

Wiele kanałów publikuje tylko nagłówek i jedno lub dwa zdania. BlindRSS może pobrać
stronę artykułu i wyodrębnić właściwy tekst, dzięki czemu panel czytania pokazuje
cały artykuł zamiast zajawki.

BlindRSS robi to zwykle wtedy, gdy przejdziesz do panelu czytania.

Jeśli witryny w ogóle nie da się odczytać, zwykle chroni ją weryfikacja przeglądarki.
Zobacz Importowanie plików cookie witryn.

## Wzbogacony widok pełnego tekstu {#rich-view}

Ctrl+Shift+H przełącza panel czytania na wzbogacony widok HTML, który pokazuje artykuł
tak jak przeglądarka. Nagłówki, listy, tabele i linki są w nim prawdziwymi elementami
strony, więc możesz się po nich poruszać poleceniami nawigacji czytnika ekranu.

Domyślny jest widok zwykłego tekstu, bo działa szybciej. Wzbogacony widok przydaje się
przy artykułach, w których struktura ma znaczenie.

Linki w tym widoku otwierają się w przeglądarce systemowej.

## Dostępna przeglądarka {#accessible-browser}

Widok, Otwórz dostępną przeglądarkę otwiera uproszczone okno BlindRSS z listą widoków,
listą artykułów i tekstem artykułu. Powstało z myślą o czytniku VoiceOver.

## Filmy z YouTube {#youtube}

Adres kanału lub playlisty YouTube dodajesz tak jak adres każdego innego kanału. Filmy
pojawiają się wtedy jako artykuły, z opisem, transkrypcją i listą rozdziałów w tekście,
więc film można czytać zamiast oglądać.

BlindRSS odtwarza filmy za pomocą yt-dlp. Opcje odtwarzania znajdziesz w Ustawienia,
YouTube:

- Plik cookie, który daje BlindRSS dostęp do filmów z ograniczeniem wiekowym i tylko dla
  wspierających kanał, które możesz oglądać na swoim koncie. Można go zaimportować
  wprost z przeglądarki albo automatycznie z plików cookies.txt w folderze Pobrane.
- „Odtwarzaj YouTube po wcześniejszym pobraniu”: wolniejszy start, ale znacznie
  pewniejsze działanie.
- Folder pamięci podręcznej odtwarzania, jego maksymalny rozmiar i przycisk, który go
  czyści.

Importuj YouTube Takeout za jednym razem subskrybuje wszystkie kanały, które już
obserwujesz.

## Fora i wątki dyskusyjne {#forums}

Dyskusje z serwisów Reddit, Lemmy, Groups.io i Google Groups BlindRSS pokazuje jako całe
wątki, a nie po jednym wpisie. Po otwarciu dyskusji masz pierwszy wpis i odpowiedzi w
jednym ciągłym tekście, który czyta się znacznie szybciej niż wątek w przeglądarce.

Subskrypcję dodajesz tak samo jak przy każdym innym kanale: wklej adres subreddita,
społeczności lub grupy. Tak samo dodasz repozytoria GitHub oraz konta i społeczności
Mastodon, Bluesky i PieFed.

## Wycinanie, kopiowanie i wklejanie {#clipboard}

Menu Edycja zawiera standardowe polecenia schowka: Wytnij (Ctrl+X), Kopiuj (Ctrl+C),
Wklej (Ctrl+V) i Zaznacz wszystko (Ctrl+A). Działają one w każdym polu tekstowym, a w
panelu czytania tylko Kopiuj i Zaznacz wszystko.

BlindRSS ma też własne polecenia kopiowania:

- Kopiuj link: adres artykułu.
- Kopiuj link multimediów: adres dźwięku lub filmu z artykułu.
- Kopiuj tekst: tekst artykułu z panelu czytania.
- Kopiuj adres URL kanału: adres wybranego kanału.
- Kopiuj link obrazu: przy artykule z obrazem.

## Wbudowany odtwarzacz {#player}

BlindRSS sam, przez VLC, odtwarza podcasty i filmy dołączone do artykułów, więc nie
musisz wychodzić z programu. Ctrl+Shift+P pokazuje lub ukrywa okno odtwarzacza i nie
przerywa odtwarzania.

Odtworzysz też filmy z serwisów takich jak YouTube, Rumble i Odysee.

„Pokazuj okno odtwarzacza po rozpoczęciu odtwarzania” w Ustawienia, Odtwarzacz
multimediów określa, czy okno odtwarzacza otwiera się samo.

## Sterowanie odtwarzaczem {#player-controls}

Klawisz Tab przechodzi w oknie odtwarzacza kolejno przez: suwak pozycji, czas, przyciski
przewijania do tyłu, odtwarzania, zatrzymania i przewijania do przodu, przyciski
przewijania o 60 sekund, Przejdź do czasu, pole prędkości, przyciski Przesyłaj i
Rozdziały, suwak głośności i pole rozdziałów.

- Ctrl+P odtwarza i wstrzymuje.
- Ctrl+S zatrzymuje.
- Ctrl+Strzałka w lewo i Ctrl+Strzałka w prawo przewijają do tyłu i do przodu, a
  przytrzymane powtarzają przewijanie. W systemie macOS służą do tego Option+Strzałka w
  lewo i Option+Strzałka w prawo.
- Ctrl+Strzałka w górę i Ctrl+Strzałka w dół zmieniają głośność.

Klawisze przewijania i głośności działają podczas odtwarzania w całym BlindRSS, także w
oknach dialogowych.

## Skróty klawiszowe odtwarzacza {#player-shortcuts}

- Ctrl+Shift+P: pokaż lub ukryj okno odtwarzacza.
- Ctrl+P: odtwórz albo wstrzymaj.
- Ctrl+S: zatrzymaj.
- Ctrl+Strzałka w lewo i Ctrl+Strzałka w prawo: przewiń do tyłu i do przodu
  (Option+Strzałka w lewo i Option+Strzałka w prawo w systemie macOS).
- Ctrl+Strzałka w górę i Ctrl+Strzałka w dół: zwiększ i zmniejsz głośność.
- Ctrl+Shift+U, Ctrl+Shift+D, Ctrl+Shift+N: szybciej, wolniej, powrót do normalnej
  prędkości.
- Ctrl+Shift+E: korektor graficzny.
- Ctrl+Shift+Strzałka w lewo i Ctrl+Shift+Strzałka w prawo: poprzedni i następny
  rozdział.
- Ctrl+Shift+C: kolejka odtwarzania.
- Ctrl+Shift+T i Ctrl+Shift+V: następny i poprzedni element w kolejce.

Te skróty, oprócz Ctrl i Ctrl+Shift ze strzałkami, można zmienić w Narzędzia, Skróty
klawiszowe. Nie wybieraj Ctrl+Shift+cyfra ani Ctrl+Shift+kropka, bo przechwytują je
Windows i niektóre dodatki NVDA.

## Prędkość odtwarzania {#playback-speed}

Odtwarzacz, Prędkość odtwarzania zmienia tempo odtwarzania multimediów od połowy
normalnej prędkości do trzykrotnej. Wysokość dźwięku pozostaje ta sama.

- Ctrl+Shift+U przyspiesza, Ctrl+Shift+D zwalnia, Ctrl+Shift+N przywraca 1x.
- Podmenu ma stałe kroki: 0.5x, 0.75x, 1x, 1.25x, 1.5x, 1.75x, 2x, 2.5x
  i 3x.
- W oknie odtwarzacza jest pole prędkości, w którym ustawisz ją bezpośrednio.

BlindRSS pamięta ostatnio wybraną prędkość. Możesz ją też ustawić w Ustawienia,
Odtwarzacz multimediów, w opcji „Domyślna prędkość odtwarzania”.

## Korektor graficzny {#equalizer}

Ctrl+Shift+E albo Odtwarzacz, Korektor graficzny otwiera dziesięciopasmowy korektor z
przedwzmacniaczem.

- „Włącz korektor” włącza i wyłącza całość.
- Każde pasmo to suwak, który przy zmianie podaje wzmocnienie.
- Zapisz jako ustawienie wstępne zapisuje bieżące ustawienie pasm pod podaną nazwą; Usuń
  ustawienie wstępne kasuje wybrane ustawienie.
- Przywróć (płaskie) ustawia wszystkie pasma na zero.

Korektor działa na wszystko, co odtwarza BlindRSS, a program pamięta jego ustawienie.

## Rozdziały {#chapters}

Podcasty i filmy YouTube często zawierają rozdziały. Gdy odtwarzany element je ma,
Odtwarzacz, Rozdziały pokazuje ich listę. Wybierz rozdział, aby do niego przejść.

- Jeśli element nie ma rozdziałów, w podmenu jest napis „Brak dostępnych rozdziałów”.
- Okno odtwarzacza ma przycisk rozdziałów i pole rozdziałów.
- Linki rozdziałów w menu kontekstowym listy artykułów otwierają strony przypisane do
  rozdziałów.

Rozdziały wczytują się w tle, więc zwykle są gotowe, zanim włączysz odtwarzanie.

## Kolejka odtwarzania {#play-queue}

Kolejka odtwarzania to lista tego, co będzie odtwarzane następnie.

- Ctrl+Shift+C otwiera okno kolejki.
- Ctrl+Shift+T i Ctrl+Shift+V odtwarzają następny i poprzedni element.
- Kolejkę zmieniasz poleceniami z menu kontekstowego listy artykułów: Dodaj do kolejki
  odtwarzania i Usuń z kolejki odtwarzania.

W oknie kolejki Odtwórz uruchamia wybrany element, Przenieś w górę i Przenieś w dół
zmieniają jego miejsce, Usuń usuwa jeden element, a Wyczyść wszystko opróżnia kolejkę.
BlindRSS pamięta kolejkę po ponownym uruchomieniu.

## Przesyłanie na inne urządzenia {#casting}

BlindRSS może wysyłać odtwarzane treści do urządzenia w twojej sieci: Chromecasta,
głośników AirPlay, urządzeń DLNA/UPnP, głośników Sonos, odtwarzaczy Roku i Kodi.
Urządzenie odtwarza odcinek dalej od tego samego miejsca. Podczas przesyłania przewijasz
tylko w oknie odtwarzacza, przyciskami lub suwakiem. Roku zaczyna od początku i nie
obsługuje przewijania.

Przycisk Przesyłaj w oknie odtwarzacza otwiera listę urządzeń. Wybierz jedno z nich.

## Pomijanie ciszy {#silence-skipping}

„Pomijaj ciszę (eksperymentalne)” w Ustawienia, Odtwarzacz multimediów wykrywa ciche
fragmenty podczas odtwarzania i pomija je, co zauważalnie skraca podcasty mówione z
długimi przerwami.

Ta opcja trochę obciąża procesor. Wyłącz ją, jeśli odtwarzanie nie jest płynne.

## Pobieranie multimediów {#downloads}

- Pobierz zapisuje dźwięk lub film wybranego artykułu.
- Pobierz jako pozwala najpierw wybrać format. Działa przy filmach z YouTube i podobnych
  serwisów.

Aby pobierać, zaznacz „Włącz pobieranie” w Ustawienia, Odtwarzacz multimediów. Folder
pobierania, zasady przechowywania i domyślny format pobierania wideo ustawisz na tej
samej karcie. Domyślny folder to BlindRSS w systemowym folderze Pobrane, a w wersji
przenośnej podcasts w folderze programu.

Postęp pojawia się w drugim polu paska stanu, a pobrane elementy BlindRSS odtwarza potem
z dysku. Archiwum podcastów może pobrać za jednym razem wszystkie odcinki podcastu.

## Ustawienia {#settings}

W Narzędzia, Ustawienia (Ctrl+przecinek) są wszystkie opcje, podzielone na karty:
Ogólne, Kanały i artykuły, YouTube, Odtwarzacz multimediów, Dostawca, Powiadomienia,
Tłumaczenie, Nagłówki list, Zaawansowane i Rozwiązywanie CAPTCHA.

Ctrl+Tab i Ctrl+Shift+Tab przechodzą między kartami; Tab przechodzi po kontrolkach
bieżącej karty. OK zatwierdza wszystkie zmiany, Anuluj je odrzuca.

F1 na dowolnej opcji otwiera sekcję przewodnika o jej karcie.

## Ustawienia: Ogólne {#settings-general}

- Język interfejsu, wybrany z listy albo zgodny z językiem systemu. Zmiana zaczyna
  działać po ponownym uruchomieniu. Zobacz Język interfejsu.
- „Zapamiętuj ostatnio wybrany kanał/folder przy starcie”.
- To, czy wyszukiwanie obejmuje tylko tytuły, czy także tekst artykułów.
- Tekst alternatywny obrazów w artykułach.
- „Potwierdzaj przed usunięciem artykułów” oraz to, co robi usuwanie: przenosi do
  Usuniętych artykułów, usuwa na stałe albo przenosi do wskazanej kategorii.
- „Tryb debugowania (pokaż konsolę przy starcie)”, który zapisuje też dziennik w pliku
  blindrss.log obok twoich danych.
- Uruchamianie i zasobnik: zamykanie do zasobnika, minimalizowanie do zasobnika,
  uruchamianie w zasobniku, uruchamianie zawsze w zmaksymalizowanym oknie oraz
  sprawdzanie aktualizacji przy starcie.
- Kopia zapasowa: automatyczna kopia danych raz dziennie i folder, w którym kopie są
  przechowywane. Zobacz Eksportowanie OPML, aby sprawdzić, co zawiera kopia zapasowa.

## Ustawienia: Kanały i artykuły {#settings-feeds}

- Interwał automatycznego odświeżania: od 30 sekund do czterech godzin albo nigdy.
- Maksymalna liczba równoczesnych odświeżeń, maksymalna liczba połączeń na host, limit
  czasu kanału oraz liczba ponownych prób po nieudanym odświeżeniu kanału.
- Maksymalna liczba widoków w pamięci podręcznej oraz „Buforuj pełny tekst w tle”.
- „Automatycznie odświeżaj kanały po uruchomieniu” i „Automatyczne odświeżanie kanałów
  dodanych w programie”: z użyciem pamięci podręcznej, w pełni po uruchomieniu albo
  zawsze w pełni.
- Przechowywanie artykułów, czyli to, jak długo program je zachowuje. Zasady
  przechowywania nie obejmują ulubionych.
- Sposób prezentacji tekstu artykułu: odczytuj nagłówki, oznaczaj elementy list
  punktorami i numerami, oznaczaj cytaty, pokazuj linki z adresem i opisuj tabele.

## Ustawienia: YouTube {#settings-youtube}

- Plik cookie dla yt-dlp z przyciskiem Przeglądaj, przyciskiem „Importuj
  z przeglądarki” i opcją automatycznego importowania plików cookies.txt
  z folderu Pobrane.
- Odczytywanie plików cookie bezpośrednio z zainstalowanej przeglądarki.
- „Odtwarzaj YouTube po wcześniejszym pobraniu”: wolniejszy start, ale
  najbardziej niezawodna opcja.
- Folder pamięci podręcznej odtwarzania YouTube, jego maksymalny rozmiar w megabajtach
  oraz przycisk „Wyczyść pamięć podręczną teraz”.
- „Pomijaj fragmenty SponsorBlock w filmach YouTube” oraz wybór rodzajów
  fragmentów do pomijania: sponsorzy, autopromocja, przypomnienia o subskrypcji,
  animacje na początek, plansze końcowe, zapowiedzi, zapychacze i fragmenty bez
  muzyki w teledyskach. Domyślnie pomijani są sponsorzy, autopromocja
  i przypomnienia o subskrypcji.

SponsorBlock to bezpłatna baza prowadzona przez wolontariuszy, która wskazuje takie
fragmenty w filmach YouTube. Gdy odtwarzanie dojdzie do jednego z nich, BlindRSS go
przeskakuje i mówi, co pominął i jak długi był to fragment. Sposób odczytywania ustawia
się w Ustawienia, Powiadomienia. Jeśli wrócisz do pominiętego fragmentu, zostanie
odtworzony. SponsorBlock nie dostaje informacji, który film oglądasz. Nie każdy film ma
zgłoszone fragmenty, a pominięcie może nastąpić odrobinę za wcześnie lub za późno.

Pliki cookie pozwalają odtwarzać filmy z ograniczeniem wiekowym i filmy tylko dla
wspierających kanał. Są też potrzebne, gdy pojawi się błąd „Sign in to confirm you're
not a bot” (zaloguj się, aby potwierdzić, że nie jesteś botem).

## Ustawienia: Odtwarzacz multimediów {#settings-media-player}

- Preferowana karta dźwiękowa albo domyślna systemowa.
- „Pomijaj ciszę (eksperymentalne)”. Zobacz Pomijanie ciszy.
- Domyślna prędkość odtwarzania.
- „Pokazuj okno odtwarzacza po rozpoczęciu odtwarzania”.
- Bufor sieciowy w milisekundach: większy opóźnia start, ale lepiej znosi wolne
  połączenie.
- Ścieżki do ffmpeg, ffprobe i yt-dlp. Jeśli zostawisz pole puste, BlindRSS sam znajdzie
  narzędzie. Wpisana ścieżka ma pierwszeństwo, a obok pola jest podane, co program
  wykrył.
- Pobieranie: czy jest włączone, folder pobierania, zasady przechowywania i domyślny
  format pobierania wideo.
- Dźwięki: czy BlindRSS odtwarza dźwięki powiadomień.

## Ustawienia: Dostawca {#settings-provider}

Tu wybierasz, gdzie znajdują się subskrypcje: lokalnie w BlindRSS albo na koncie
hostowanym. Zobacz Konta online i dostawcy, aby poznać wymagania każdego z nich.

Karta pokazuje aktywnego dostawcę i dane logowania do niego: adres oraz klucz API
Miniflux, identyfikator i klucz aplikacji Inoreader z przyciskiem Autoryzuj Inoreader
albo adres e-mail i hasło do The Old Reader lub BazQux. Przycisk Wyczyść autoryzację
wylogowuje z konta Inoreader.

Lokalny dostawca korzysta z kanałów dodawanych w aplikacji przez Dodaj kanał i
Importuj OPML.

## Ustawienia: Powiadomienia {#settings-notifications}

- „Włącz powiadomienia o nowych artykułach” oraz to, czy w tekście powiadomienia pojawia
  się nazwa kanału.
- Maksymalna liczba powiadomień na odświeżenie oraz to, czy po osiągnięciu limitu jest
  pokazywane powiadomienie podsumowujące.
- Przycisk Testowe powiadomienie od razu wysyła próbne powiadomienie.
- Przycisk Wyklucz kanały pozwala wybrać kanały, z których nie dostaniesz powiadomień.
- Komunikaty: zdarzenia, które BlindRSS przekazuje bezpośrednio czytnikowi ekranu. Każde
  ustawia się osobno, a przycisk Komunikat testowy wysyła próbę mową i brajlem.

## Ustawienia: Tłumaczenie {#settings-translate}

Tu włączysz automatyczne tłumaczenie treści artykułów i wybierzesz usługę, która je
wykonuje.

- „Włącz automatyczne tłumaczenie treści artykułów”.
- Dostawca: Grok (xAI), Groq, OpenAI, OpenRouter, Gemini albo Qwen.
- Język docelowy, wybrany z listy lub wpisany jako kod, na przykład en, es, fr albo
  pt-BR.
- Klucz API wybranego dostawcy i opcjonalnie konkretny model. Listę modeli dostępnych w
  OpenRouter pobiera przycisk „Wczytaj modele OpenRouter”.

Grok i Groq to różne usługi o myląco podobnych nazwach: Grok należy do xAI, a jego
klucze z console.x.ai zaczynają się od „xai-”; Groq udostępnia modele LLaMA i Mistral, a
jego bezpłatne klucze z console.groq.com zaczynają się od „gsk_”.

Te ustawienia dotyczą tekstu artykułów. Aby zmienić język interfejsu BlindRSS, zobacz
Język interfejsu.

## Ustawienia: Nagłówki list {#settings-list-headers}

Tu ustawiasz globalny układ kolumn listy artykułów: które kolumny się pojawiają i w
jakiej kolejności. Zobacz Kolumny listy artykułów.

Inny układ dla pojedynczego kanału ustawisz we Właściwościach kanału.

## Ustawienia: Zaawansowane {#settings-advanced}

- Lokalizacja przechowywania danych: baza danych i ustawienia w folderze danych
  użytkownika albo w folderze instalacyjnym aplikacji; obie ścieżki są pokazane. Druga
  opcja przydaje się w instalacji przenośnej.
- Aktualizacje: „Automatycznie instaluj aktualizacje bez potwierdzenia”.
- Identyfikacja przeglądarki: przeglądarka, za którą BlindRSS podaje się przy pobieraniu
  kanałów, albo wpisany własny ciąg User-Agent. Obowiązujący ciąg jest pokazany poniżej.
  Ma to znaczenie przy witrynach, które blokują nieznane programy.
- Wyszukiwanie filmów: „Włącz strony dla dorosłych w wyszukiwaniu wideo”, domyślnie
  wyłączone.

## Ustawienia: Rozwiązywanie CAPTCHA {#settings-captcha}

Opcjonalna, płatna usługa na wypadek, gdy witryna pokazuje CAPTCHA, a zaimportowane
pliki cookie nie pomagają.

„Włącz usługę rozwiązywania CAPTCHA” ją uruchamia, a w polu klucza API wpisz klucz
swojego konta w tej usłudze. Każde rozwiązanie kosztuje, dlatego usługa jest domyślnie
wyłączona, a BlindRSS sięga po nią dopiero wtedy, gdy wszystko inne zawiedzie.

Najpierw spróbuj zaimportować pliki cookie (zobacz Importowanie plików cookie witryn);
to nic nie kosztuje i w większości przypadków wystarcza.

## Konta online i dostawcy {#providers}

BlindRSS może sam przechowywać subskrypcje albo odczytywać je z konta hostowanego.
Wybierasz to w Ustawienia, Dostawca.

- Lokalnie: subskrypcje są tylko na tym komputerze.
- Miniflux: wymaga adresu serwera Miniflux i klucza API z ustawień konta Miniflux.
- Inoreader: wymaga identyfikatora i klucza aplikacji ze strony dla deweloperów
  Inoreader. Potem zaloguj się przyciskiem Autoryzuj Inoreader.
- The Old Reader: wymaga adresu e-mail konta i hasła.
- BazQux: wymaga adresu e-mail konta i hasła.

Przy dostawcy hostowanym stan przeczytania, subskrypcje i kategorie są zapisane na
koncie, więc masz je na każdym urządzeniu zalogowanym na to samo konto. Niektórzy
dostawcy przechowują kategorie na jednej płaskiej liście, bez podkategorii. BlindRSS
informuje wtedy o tym.

## Powiadomienia {#notifications}

BlindRSS może wyświetlać powiadomienie systemowe, gdy przychodzą nowe artykuły, zgodnie
z opcjami w Ustawienia, Powiadomienia.

- Powiadomienia są domyślnie wyłączone. Włącza je opcja „Włącz powiadomienia o nowych
  artykułach”.
- W tekście może być nazwa kanału.
- Limit określa, ile powiadomień może przyjść przy jednym odświeżeniu. Po jego
  osiągnięciu może się pojawić powiadomienie podsumowujące.
- Poszczególne kanały można wykluczyć przyciskiem Wyklucz kanały w Ustawieniach albo
  przez „Powiadomienia dla tego kanału” w menu kontekstowym kanału.
- Reguła filtrowania może pominąć powiadomienie dla pasujących artykułów.

Niezależnie od tego Komunikaty przekazują wybrane zdarzenia wprost do czytnika ekranu
(NVDA lub JAWS), mową i brajlem. Docierają nawet wtedy, gdy powiadomienie systemowe nie
dotrze.

## Tłumaczenie artykułów {#translation}

Gdy włączysz tłumaczenie w Ustawienia, Tłumaczenie, wybrana usługa AI tłumaczy tekst
artykułu na język docelowy podczas czytania.

BlindRSS pamięta tłumaczenie do zamknięcia programu. Po ponownym uruchomieniu tłumaczy
artykuł od nowa i płacisz jeszcze raz. Tłumaczenie wymaga połączenia z internetem i
własnego klucza API wybranej usługi.

Język samego programu ustawia się osobno. Zobacz Język interfejsu.

## Importowanie plików cookie witryn {#site-cookies}

Niektóre witryny umieszczają przed treścią stronę weryfikacji przeglądarki, zwykle test
Cloudflare „checking your browser”. BlindRSS próbuje przejść taki test sam, ale nie
zawsze mu się udaje. Możesz mu wtedy przekazać pliki cookie ze swojej przeglądarki.

Służy do tego Narzędzia, Importuj pliki cookie witryny:

1. Otwórz witrynę w przeglądarce internetowej i poczekaj, aż w pełni się załaduje.
2. Wyeksportuj jej pliki cookie do pliku cookies.txt za pomocą rozszerzenia przeglądarki
   o tej samej nazwie. Dla przeglądarek opartych na Chrome okno dialogowe zawiera link
   do rozszerzenia „Get cookies.txt LOCALLY”.
3. Wybierz wyeksportowany plik w oknie dialogowym.
4. Wklej ciąg User-Agent swojej przeglądarki w pole poniżej. Aby go poznać, wyszukaj w
   sieci „what is my user agent”. Cloudflare przyjmuje plik cookie tylko z tym
   User-Agent, dla którego go wydano.

W przypadku przeglądarek z rodziny Firefox wystarczy jeden przycisk: „Importuj z
przeglądarki” odczytuje bezpośrednio ich bazę plików cookie. Przeglądarki oparte na
Chromium potrzebują rozszerzenia. Zamiast tego możesz włączyć w Ustawienia, YouTube
odczytywanie plików cookie z zainstalowanych przeglądarek.

## Skróty klawiszowe {#keyboard-shortcuts}

Narzędzia, Skróty klawiszowe wyświetla polecenia BlindRSS pogrupowane według kategorii,
wraz z ich skrótami, i pozwala te skróty zmieniać. Nie zmienisz tylko tych z kategorii
„Klawisze stałe”.

- Zaznacz polecenie i wybierz Zmień skrót. W oknie, które się otworzy, naciśnij nową
  kombinację klawiszy.
- Usuń skrót zostawia polecenie bez skrótu; nadal działa ono z menu.
- Przywróć wszystkie domyślne przywraca pierwotne skróty programu.

Te skróty mają pierwszeństwo przed klawiszami przypisanymi w menu i działają w całym
oknie, także gdy fokus ma okno odtwarzacza. Filtry, odświeżanie i zmiana prędkości są
odczytywane tylko po użyciu skrótu.

## Domyślne skróty klawiszowe {#shortcuts-reference}

Kanały:

- Ctrl+N: Dodaj kanał.
- F5: Odśwież kanały. Shift+F5: Zatrzymaj odświeżanie. Ctrl+F5: Odśwież wybrany kanał.
- F2: Edytuj kanał lub kategorię.
- Ctrl+Shift+R: Oznacz wszystkie elementy jako przeczytane.
- Ctrl+Shift+F: Znajdź podcast lub kanał RSS.

Artykuły i widoki:

- Ctrl+D: dodaj do Ulubionych albo usuń z nich.
- Backspace: przełącz przeczytany i nieprzeczytany. Delete: usuń. Shift+Delete: usuń bez
  potwierdzenia.
- Ctrl+E: przenieś fokus do pola wyszukiwania.
- Ctrl+Shift+H: wzbogacony widok pełnego tekstu.
- Ctrl+1 do Ctrl+3: wszystkie, nieprzeczytane, przeczytane. Ctrl+4 do Ctrl+6: multimedia
  i bez multimediów, tylko z multimediami, tylko bez multimediów.

Odtwarzacz:

- Ctrl+P: odtwórz albo wstrzymaj. Ctrl+S: zatrzymaj. Ctrl+Shift+P: pokaż lub ukryj odtwarzacz.
- Ctrl+Strzałka w lewo i Ctrl+Strzałka w prawo: przewiń. Ctrl+Strzałka w górę i
  Ctrl+Strzałka w dół: głośność.
- Ctrl+Shift+U, Ctrl+Shift+D, Ctrl+Shift+N: przyspiesz, zwolnij, normalna prędkość.
- Ctrl+Shift+E: korektor graficzny.
- Ctrl+Shift+Strzałka w lewo i Ctrl+Shift+Strzałka w prawo: poprzedni i następny
  rozdział.
- Ctrl+Shift+C: kolejka odtwarzania. Ctrl+Shift+T i Ctrl+Shift+V: następny i poprzedni.

Aplikacja:

- F1: ten przewodnik, otwarty w sekcji dotyczącej używanego elementu.
- Ctrl+przecinek: Ustawienia.
- Ctrl+Shift+A: odczytaj uruchomioną wersję.
- Ctrl+X, Ctrl+C, Ctrl+V, Ctrl+A: wytnij, kopiuj, wklej, zaznacz wszystko.

Większość pozostałych poleceń domyślnie nie ma skrótu. Nadasz go w Narzędzia, Skróty
klawiszowe. Skrót musi zawierać Ctrl, Alt lub Shift albo być klawiszem funkcyjnym.

## Język interfejsu {#language}

Interfejs BlindRSS jest przetłumaczony na szesnaście języków. W Ustawienia, Ogólne
wybierzesz jeden z nich albo zostawisz język systemu. Zmiana zaczyna działać po ponownym
uruchomieniu.

Tłumaczenia przychodzą z nowymi wersjami aplikacji, ale też pomiędzy nimi, więc na
poprawione tłumaczenie nie musisz czekać do następnej wersji.

Ten przewodnik wyświetla się w tym samym języku co cały program, jeśli istnieje jego
tłumaczenie. W przeciwnym razie po angielsku.

## Ikona w zasobniku {#tray}

BlindRSS może działać w zasobniku systemowym. W Ustawienia, Ogólne włączysz osobno
zamykanie do zasobnika, minimalizowanie do zasobnika i uruchamianie w zasobniku.

Ikona w zasobniku pozwala sterować odtwarzaniem i ponownie otworzyć główne okno. W
Windows Ctrl+Alt+B pokazuje lub ukrywa BlindRSS z dowolnego programu. Ten skrót zmienisz
w Ustawienia, Ogólne.

## Dodawanie skrótów na pulpicie {#desktop-shortcuts}

Plik, Dodaj skróty tworzy skróty do BlindRSS na pulpicie, w menu Start i na pasku zadań.
Zaznacz te, które chcesz, i wybierz OK. BlindRSS poda wynik dla każdego z nich.

## Sprawdzanie aktualizacji {#updates}

Pomoc, Sprawdź aktualizacje sprawdza, czy dostępna jest nowsza wersja, i proponuje jej
instalację.

Przed instalacją BlindRSS sprawdza, czy pobrany plik jest autentyczny. Jeśli nie jest,
nie zainstaluje go.

„Sprawdzaj aktualizacje przy starcie” w Ustawienia, Ogólne robi to automatycznie, a
„Automatycznie instaluj aktualizacje bez potwierdzenia” w Ustawienia, Zaawansowane
instaluje je bez pytania.

## Odczytywanie wersji {#version}

Pomoc, Odczytaj wersję (Ctrl+Shift+A) odczytuje numer uruchomionej wersji BlindRSS.

## O programie BlindRSS {#about}

Pomoc, O programie pokazuje wersję, autora oraz linki, między innymi do profilu na
GitHubie, repozytorium i dziennika zmian.

BlindRSS jest objęty licencją MIT: możesz go używać, zmieniać, rozpowszechniać lub
pakować do repozytoriów dystrybucji bez pytania o zgodę.

## Korzystanie z okna pomocy {#help-window}

To proste okno do czytania przewodnika, w pełni obsługiwane z klawiatury.

- Spis treści zawiera wszystkie sekcje. Przechodź po nim strzałkami; wybranie sekcji
  przewija tekst do niej i odczytuje jej tytuł.
- Tekst możesz czytać wiersz po wierszu, zaznaczać i kopiować.
- Ctrl+F przenosi do pola wyszukiwania. Wpisz słowo i naciśnij Enter, aby przejść do
  następnego wystąpienia.
- F3 znajduje następne wystąpienie, Shift+F3 poprzednie. Za końcem przewodnika
  wyszukiwanie przechodzi na początek i odwrotnie.
- Tab i Shift+Tab przechodzą między polem wyszukiwania, spisem treści i tekstem.
- Escape zamyka okno.

F1 w dowolnym miejscu BlindRSS otwiera to okno w sekcji dotyczącej używanego elementu:
kontrolki z fokusem, aktywnego okna dialogowego, podświetlonego elementu menu albo
odtwarzacza. Gdy nie ma dla niego sekcji, przewodnik otwiera się na początku.

Przewodnik jest wyświetlany w języku interfejsu BlindRSS, gdy jego tłumaczenie istnieje,
a w przeciwnym razie po angielsku.

## Rozwiązywanie problemów {#troubleshooting}

Kanał przestał się aktualizować. Poszukaj przyczyny w Kanałach z błędami. Jeśli kanał
zmienił adres, popraw go we Właściwościach kanału. Jeśli witryna żąda weryfikacji
przeglądarki, zaimportuj jej pliki cookie (zobacz Importowanie plików cookie witryn).

Film YouTube nie chce się odtworzyć. Zaimportuj pliki cookie YouTube w Ustawienia,
YouTube i włącz „Odtwarzaj YouTube po wcześniejszym pobraniu”. Błąd „Sign in to confirm
you're not a bot” (zaloguj się, aby potwierdzić, że nie jesteś botem) zawsze dotyczy
plików cookie.

Odtwarzanie zacina się. Zwiększ bufor sieciowy w Ustawienia, Odtwarzacz multimediów i
wyłącz opcję „Pomijaj ciszę (eksperymentalne)”, która obciąża procesor.

Z witryny nic nie przychodzi. Zmień identyfikację przeglądarki w Ustawienia,
Zaawansowane; niektóre witryny z góry odrzucają nieznane programy.

Po uruchomieniu polecenia nic nie słychać. Sprawdź Komunikaty w Ustawienia,
Powiadomienia: każde zdarzenie można osobno włączyć lub wyłączyć, jest też przycisk
testowy.

Coś zachowuje się dziwnie i chcesz to zgłosić. Włącz tryb debugowania w Ustawienia,
Ogólne i uruchom BlindRSS ponownie. Potem wywołaj problem jeszcze raz i dołącz plik
blindrss.log zapisany obok ustawień i danych.

## Pomoc techniczna i społeczność {#support}

Błędy i prośby o nowe funkcje zgłaszaj na GitHubie, pod adresem
github.com/serrebidev/BlindRSS/issues.

Odpowiedzi na pytania, pomoc i wiadomości o nowych wersjach najszybciej znajdziesz w
grupie SerrebiProjects na Telegramie, pod adresem t.me/SerrebiProjects.

Tłumaczenia są zawsze mile widziane. Jeśli znasz jeden z obsługiwanych języków i coś
brzmi niepoprawnie, pull request z poprawką niemal na pewno zostanie przyjęty. Układ
plików opisuje locale/README.md w repozytorium. To samo dotyczy tego przewodnika:
przetłumaczoną wersję zapisz jako docs/help/<language>.md, ze znacznikami {#anchor}
dokładnie takimi jak w pliku angielskim, aby pomoc kontekstowa działała.
