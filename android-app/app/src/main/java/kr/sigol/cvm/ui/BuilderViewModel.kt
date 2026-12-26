package kr.sigol.cvm.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kr.sigol.cvm.data.AssembleReq
import kr.sigol.cvm.data.CvmApi

data class BuilderState(
    val modules: List<String> = emptyList(),
    val selected: Set<String> = emptySet(),
    val order: List<String> = emptyList(),
    val status: String = "IDLE",
)

class BuilderViewModel(private val api: CvmApi) : ViewModel() {
    private val _state = MutableStateFlow(BuilderState())
    val state: StateFlow<BuilderState> = _state

    fun load() = viewModelScope.launch {
        runCatching { api.modules().keys.sorted() }
            .onSuccess { m -> _state.update { it.copy(modules = m, status = "LOADED") } }
            .onFailure { _state.update { s -> s.copy(status = "ERROR: ${it.message}") } }  // fail closed: no fake data
    }

    fun toggle(id: String) = _state.update {
        it.copy(selected = if (id in it.selected) it.selected - id else it.selected + id)
    }

    fun assemble() = viewModelScope.launch {
        runCatching { api.assemble(AssembleReq(_state.value.selected.toList())) }
            .onSuccess { r -> _state.update { it.copy(order = r.order, status = "ASSEMBLED ${r.bytes}B") } }
            .onFailure { e -> _state.update { it.copy(order = emptyList(), status = "REJECTED: ${e.message}") } }
    }
}
