package kr.sigol.cvm

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import kr.sigol.cvm.data.CvmApi
import kr.sigol.cvm.ui.BuilderViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Replace with your HTTPS backend URL (cleartext is disabled in the manifest).
        val api = Retrofit.Builder().baseUrl("https://cvm.example.invalid/")
            .addConverterFactory(GsonConverterFactory.create()).build().create(CvmApi::class.java)
        setContent { MaterialTheme { ModuleBuilder(viewModel { BuilderViewModel(api) }) } }
    }
}

@Composable
fun ModuleBuilder(vm: BuilderViewModel) {
    val s by vm.state.collectAsState()
    LaunchedEffect(Unit) { vm.load() }
    Column(Modifier.padding(16.dp)) {
        Text("SIGOL CVM — Module Builder", style = MaterialTheme.typography.titleLarge)
        Text("Status: ${s.status}")
        LazyColumn(Modifier.weight(1f)) {
            items(s.modules) { id ->
                Row { Checkbox(id in s.selected, { vm.toggle(id) }); Text(id) }
            }
        }
        if (s.order.isNotEmpty()) Text("Order: ${s.order.joinToString(" → ")}")
        Button(onClick = { vm.assemble() }, enabled = s.selected.isNotEmpty()) { Text("Assemble") }
    }
}
