package fr.mawena.jarvis

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import fr.mawena.jarvis.ffi.ccsConnect
import fr.mawena.jarvis.ffi.ccsDisconnect
import fr.mawena.jarvis.ffi.ccsServer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Connexion de l'oreille à CCS (serveur, identifiant, mot de passe, code TOTP) : hors du
 * Wi-Fi du PC, le lien passe par le relais. Le mot de passe ne quitte pas ce champ : ni
 * préférence, ni journal, ni état sauvegardé ; Rust ne garde que le jeton d'appareil.
 */
class CcsActivity : Activity() {
    private val scope = MainScope()

    private lateinit var current: TextView
    private lateinit var serverField: EditText
    private lateinit var userField: EditText
    private lateinit var passwordField: EditText
    private lateinit var codeField: EditText
    private lateinit var connect: Button
    private lateinit var disconnect: Button
    private lateinit var message: TextView
    private var busy = false

    private val dataDir: String get() = filesDir.absolutePath

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_ccs)
        title = getString(R.string.ccs_title)
        current = findViewById(R.id.current)
        serverField = findViewById(R.id.server)
        userField = findViewById(R.id.user)
        passwordField = findViewById(R.id.password)
        codeField = findViewById(R.id.code)
        connect = findViewById(R.id.connect)
        disconnect = findViewById(R.id.disconnect)
        message = findViewById(R.id.message)

        if (savedInstanceState == null) {
            serverField.setText(ccsServer(dataDir) ?: getString(R.string.ccs_server_default))
        }
        connect.setOnClickListener { connect() }
        disconnect.setOnClickListener { confirmDisconnect() }
        showCurrent()
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    private fun showCurrent() {
        val server = ccsServer(dataDir)
        current.text = if (server != null) getString(R.string.ccs_current_on, server) else getString(R.string.ccs_current_off)
        disconnect.visibility = if (server != null) android.view.View.VISIBLE else android.view.View.GONE
    }

    private fun connect() {
        if (busy) return
        val server = serverField.text.toString().trim()
        val user = userField.text.toString().trim()
        val password = passwordField.text.toString()
        val code = codeField.text.toString().filter { it.isDigit() }
        if (server.isEmpty() || user.isEmpty() || password.isEmpty() || code.isEmpty()) {
            message.setText(R.string.ccs_missing)
            return
        }
        val name = Prefs.name(this)
        setBusy(true)
        message.setText(R.string.ccs_busy)
        scope.launch {
            val outcome = withContext(Dispatchers.IO) {
                runCatching { ccsConnect(dataDir, server, user, password, code, name) }
            }
            setBusy(false)
            // Le code TOTP ne sert qu'une fois ; le mot de passe s'efface dès qu'il a servi.
            codeField.text.clear()
            outcome.onSuccess {
                passwordField.text.clear()
                showCurrent()
                message.text = if (restartEngine()) {
                    getString(R.string.ccs_done_restarted, server)
                } else {
                    getString(R.string.ccs_done, server)
                }
            }.onFailure { e ->
                message.text = describe(e)
            }
        }
    }

    private fun confirmDisconnect() {
        if (busy) return
        AlertDialog.Builder(this)
            .setMessage(R.string.ccs_disconnect_confirm)
            .setPositiveButton(R.string.yes) { _, _ -> disconnect() }
            .setNegativeButton(R.string.no, null)
            .show()
    }

    private fun disconnect() {
        setBusy(true)
        scope.launch {
            val outcome = withContext(Dispatchers.IO) { runCatching { ccsDisconnect(dataDir) } }
            setBusy(false)
            showCurrent()
            outcome.onSuccess {
                restartEngine()
                message.setText(R.string.ccs_disconnected)
            }.onFailure { e ->
                message.text = describe(e)
            }
        }
    }

    /** Relance le moteur s'il tourne (l'activité est visible : le micro lui est rendu). */
    private fun restartEngine(): Boolean {
        if (!ListenService.isRunning()) return false
        ListenService.send(this, ListenService.ACTION_RESTART)
        return true
    }

    private fun describe(e: Throwable): String {
        val (kind, detail) = CcsErrors.describe(e)
        return when (kind) {
            CcsErrors.Kind.SERVER -> getString(R.string.ccs_error_server, detail)
            CcsErrors.Kind.REFUSED -> getString(R.string.ccs_error_refused, detail)
            CcsErrors.Kind.UNREACHABLE -> getString(R.string.ccs_error_unreachable, detail)
            CcsErrors.Kind.IO -> getString(R.string.ccs_error_io, detail)
            CcsErrors.Kind.OTHER -> getString(R.string.ccs_error_other, detail)
        }
    }

    private fun setBusy(value: Boolean) {
        busy = value
        connect.isEnabled = !value
        disconnect.isEnabled = !value
    }
}
