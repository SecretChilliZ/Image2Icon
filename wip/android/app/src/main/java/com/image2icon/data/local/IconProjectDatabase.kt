package com.image2icon.data.local

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import kotlinx.coroutines.flow.Flow

@Entity(tableName = "pack_projects")
data class PackProjectEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val name: String,
    /** One of [com.image2icon.domain.imaging.MaskShape] names. */
    val maskShape: String = "SQUIRCLE",
    val backgroundColor: Int = 0x00000000,
    val createdAt: Long = System.currentTimeMillis()
)

@Entity(
    tableName = "icon_mappings",
    indices = [Index(value = ["projectId", "componentInfo"], unique = true)]
)
data class IconMappingEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val projectId: Long,
    val targetPackage: String,
    val targetActivity: String,
    /** Format: ComponentInfo{package/activity} */
    val componentInfo: String,
    /** icon_slot_XXXX, assigned at export time. */
    val slotName: String = "",
    val processedPngPath: String
)

@Dao
interface PackProjectDao {
    @Query("SELECT * FROM pack_projects ORDER BY createdAt DESC")
    fun observeAll(): Flow<List<PackProjectEntity>>

    @Query("SELECT * FROM pack_projects WHERE id = :id")
    suspend fun getById(id: Long): PackProjectEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(project: PackProjectEntity): Long

    @Query("DELETE FROM pack_projects WHERE id = :id")
    suspend fun delete(id: Long)
}

@Dao
interface IconMappingDao {
    @Query("SELECT * FROM icon_mappings WHERE projectId = :projectId ORDER BY id ASC")
    fun observeForProject(projectId: Long): Flow<List<IconMappingEntity>>

    @Query("SELECT * FROM icon_mappings WHERE projectId = :projectId ORDER BY id ASC")
    suspend fun getForProject(projectId: Long): List<IconMappingEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(mapping: IconMappingEntity): Long

    @Query("DELETE FROM icon_mappings WHERE projectId = :projectId AND componentInfo = :componentInfo")
    suspend fun delete(projectId: Long, componentInfo: String)

    @Query("DELETE FROM icon_mappings WHERE projectId = :projectId")
    suspend fun deleteForProject(projectId: Long)
}

@Database(
    entities = [PackProjectEntity::class, IconMappingEntity::class],
    version = 1,
    exportSchema = false
)
abstract class IconProjectDatabase : RoomDatabase() {
    abstract fun projectDao(): PackProjectDao
    abstract fun mappingDao(): IconMappingDao

    companion object {
        @Volatile
        private var instance: IconProjectDatabase? = null

        fun get(context: Context): IconProjectDatabase = instance ?: synchronized(this) {
            instance ?: Room.databaseBuilder(
                context.applicationContext,
                IconProjectDatabase::class.java,
                "icon_projects.db"
            ).build().also { instance = it }
        }
    }
}
