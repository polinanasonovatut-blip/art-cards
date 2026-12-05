"""Точные запросы для поиска фото на Викискладе, когда в статье Википедии картинки нет.
q — поисковый запрос, must — слова, которые обязательно есть в имени файла (через | — любой из вариантов)."""
IMG = {
 "giotto-kiss": {"q": "Giotto Scrovegni Kiss of Judas", "must": ["giotto"]},
 "pietro-birth-virgin": {"q": "Pietro Lorenzetti Birth of the Virgin Siena", "must": ["lorenzetti"]},
 "donatello-david": {"q": "Donatello David bronze Bargello", "must": ["donatello"]},
 "giambologna-sabines": {"q": "Giambologna Rape of the Sabine Women Loggia dei Lanzi", "must": ["sabin"]},
 "cheat-diamonds": {"q": "Georges de La Tour Cheat Ace of Diamonds Louvre", "must": ["diamond"]},
 "degas-dance-class": {"q": "Degas La Classe de danse Orsay", "must": ["degas", "danse|dance"]},
 "surikov-morozova": {"q": "Surikov Boyarynya Morozova painting", "must": ["surikov|суриков", "morozova|морозова"]},
 "novgorod-sophia": {"q": "Saint Sophia Cathedral Veliky Novgorod", "must": ["sophia", "novgorod"]},
 "kremlin-dormition": {"q": "Dormition Cathedral Moscow Kremlin", "must": ["kremlin|кремл", "dormition|assumption|успенск"]},
 "theophanes-spas": {"q": "Theophanes the Greek fresco Ilyina street Novgorod", "must": ["theophan|feofan|феофан"]},
 "levitsky-borshchova": {"q": "Levitsky Borshchova Smolyanka", "must": ["levitsk|левицк"]},
 "levitan-eternal": {"q": "Levitan Above Eternal Peace", "must": ["levitan"]},
}
