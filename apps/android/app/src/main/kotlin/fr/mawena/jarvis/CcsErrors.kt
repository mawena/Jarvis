package fr.mawena.jarvis

import fr.mawena.jarvis.ffi.EarException

/**
 * Erreurs de `ccsConnect` rangées pour l'écran « Connexion à CCS » : le genre choisit la
 * phrase (strings_ccs.xml), le détail vient du texte rédigé en Rust.
 */
object CcsErrors {
    enum class Kind { SERVER, REFUSED, UNREACHABLE, IO, OTHER }

    data class Described(val kind: Kind, val detail: String)

    /** Préfixe de `EarError::Refused`, rédigé pour l'appairage au PC : faux pour CCS. */
    private const val REFUSED_PREFIX = "appairage refusé par le PC : "

    fun describe(e: Throwable): Described {
        val raw = e.message?.trim().orEmpty()
        return when (e) {
            is EarException.InvalidUri -> Described(Kind.SERVER, raw)
            is EarException.Refused -> Described(Kind.REFUSED, raw.removePrefix(REFUSED_PREFIX))
            // « serveur CCS injoignable : … » : la phrase commence par lui.
            is EarException.Unreachable -> Described(Kind.UNREACHABLE, raw.replaceFirstChar { it.uppercaseChar() })
            is EarException.Io -> Described(Kind.IO, raw)
            else -> Described(Kind.OTHER, raw.ifEmpty { e.javaClass.simpleName })
        }
    }
}
