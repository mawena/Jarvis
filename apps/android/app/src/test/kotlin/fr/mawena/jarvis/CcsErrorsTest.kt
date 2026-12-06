package fr.mawena.jarvis

import fr.mawena.jarvis.ffi.EarException
import org.junit.Assert.assertEquals
import org.junit.Test

class CcsErrorsTest {
    @Test
    fun refusSansLePrefixeDuPc() {
        val e = EarException.Refused("appairage refusé par le PC : code à 6 chiffres de CCS requis")
        assertEquals(
            CcsErrors.Described(CcsErrors.Kind.REFUSED, "code à 6 chiffres de CCS requis"),
            CcsErrors.describe(e),
        )
    }

    @Test
    fun injoignableCommenceParUneMajuscule() {
        val e = EarException.Unreachable("serveur CCS injoignable : délai dépassé")
        assertEquals(
            CcsErrors.Described(CcsErrors.Kind.UNREACHABLE, "Serveur CCS injoignable : délai dépassé"),
            CcsErrors.describe(e),
        )
    }

    @Test
    fun adresseInvalide() {
        val e = EarException.InvalidUri("adresse illisible")
        assertEquals(CcsErrors.Kind.SERVER, CcsErrors.describe(e).kind)
    }

    @Test
    fun autreErreur() {
        assertEquals(CcsErrors.Kind.OTHER, CcsErrors.describe(IllegalStateException("x")).kind)
    }
}
