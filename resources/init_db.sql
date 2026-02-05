-- Database initialization script for Task Service
-- Run this script as MySQL root user to create the database and user

-- Create database
CREATE DATABASE IF NOT EXISTS aimldatasetdb
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

-- Switch to taskdb
USE aimldatasetdb;

-- Create tasks table
CREATE TABLE IF NOT EXISTS util_tasks (
    id VARCHAR(36) PRIMARY KEY,
    command VARCHAR(500) NOT NULL,
    parameters JSON DEFAULT NULL,
    status ENUM('pending', 'running', 'completed', 'failed', 'cancelled') NOT NULL DEFAULT 'pending',
    result TEXT DEFAULT NULL,
    exit_code VARCHAR(10) DEFAULT NULL,
    locked_by VARCHAR(255) DEFAULT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    started_at DATETIME DEFAULT NULL,
    completed_at DATETIME DEFAULT NULL,
    INDEX ix_tasks_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create alembic version table for migrations tracking
CREATE TABLE IF NOT EXISTS alembic_version (
    version_num VARCHAR(32) NOT NULL,
    PRIMARY KEY (version_num)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Insert initial migration version (matches 001_create_tasks_table.py)
INSERT IGNORE INTO alembic_version (version_num) VALUES ('001');
