package kr.sigol.cvm.data

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

data class ModuleInfo(val file: String, val deps: List<String>)
data class AssembleReq(val modules: List<String>)
data class AssembleRes(val order: List<String>, val bytes: Int)

/** Client only. Trust decisions (attestation, key release) happen on the server. */
interface CvmApi {
    @GET("modules") suspend fun modules(): Map<String, ModuleInfo>
    @POST("assemble") suspend fun assemble(@Body req: AssembleReq): AssembleRes
}
