## By j6hf - ecrivain_json.py
## Pas de betises avec mon bot

from __future__ import annotations

import copy
import logging
import threading
import time

from core.fichiers_serveur import guild_partitions, write_dataset

LOGGER = logging.getLogger("monbot.persistence.ecrivain")

_FICHIERS_GLOBAUX = {
    "owner_data.json",
    "stats_globales.json",
    "avis_cooldowns.json",
    "premium_data.json",
}


class _Ecrivain:
    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._attente: dict[str, dict] = {}
        self._derniers: dict[str, dict] = {}
        self._fil: threading.Thread | None = None
        self._fichier_en_cours: str | None = None
        self._erreurs: list[tuple[str, Exception]] = []

    def planifier(self, fichier: str, data: dict) -> None:
        instantane = copy.deepcopy(data)
        with self._condition:
            self._attente[fichier] = instantane
            self._demarrer()
            self._condition.notify_all()

    def _demarrer(self) -> None:
        if self._fil is not None and self._fil.is_alive():
            return
        self._fil = threading.Thread(
            target=self._boucle,
            name="monbot-json-writer",
            daemon=True,
        )
        self._fil.start()

    def _boucle(self) -> None:
        while True:
            with self._condition:
                while not self._attente:
                    self._condition.wait()
                fichier = next(iter(self._attente))
                instantane = self._attente.pop(fichier)
                self._fichier_en_cours = fichier
            try:
                self._ecrire(fichier, instantane)
            except Exception as exc:
                LOGGER.exception("Écriture impossible pour %s", fichier)
                with self._condition:
                    self._erreurs.append((fichier, exc))
            finally:
                with self._condition:
                    self._fichier_en_cours = None
                    self._condition.notify_all()

    def _ecrire(self, fichier: str, instantane: dict) -> None:
        if fichier in _FICHIERS_GLOBAUX:
            write_dataset(fichier, instantane)
            return

        partitions = guild_partitions(fichier, instantane)
        precedentes = self._derniers.get(fichier)

        if precedentes is None:
            serveurs = None
        else:
            serveurs = {
                serveur for serveur, valeur in partitions.items()
                if precedentes.get(serveur) != valeur
            }
            serveurs.update(
                serveur for serveur in precedentes if serveur not in partitions
            )
            if not serveurs:
                return

        write_dataset(fichier, instantane, guilds=serveurs)
        self._derniers[fichier] = partitions

    def _attendre(self, occupe, delai: float) -> None:
        limite = time.monotonic() + delai
        while occupe():
            restant = limite - time.monotonic()
            if restant <= 0:
                raise RuntimeError(
                    "Écriture des données non terminée dans le délai imparti."
                )
            self._condition.wait(timeout=restant)

    def vider(self, delai: float = 30.0) -> None:
        with self._condition:
            self._erreurs.clear()
            self._attendre(
                lambda: bool(self._attente) or self._fichier_en_cours is not None,
                delai,
            )
            erreurs = list(self._erreurs)
            self._erreurs.clear()

        if erreurs:
            fichier, erreur = erreurs[0]
            raise RuntimeError(
                f"Sauvegarde incomplète des données : {fichier}"
            ) from erreur

    def vider_fichier(self, fichier: str, delai: float = 30.0) -> None:
        with self._condition:
            self._attendre(
                lambda: fichier in self._attente
                or self._fichier_en_cours == fichier,
                delai,
            )


ecrivain = _Ecrivain()
